"""Load, clean, de-duplicate and split the datasets reproducibly.

Leakage control:
  1. Exact/normalized duplicates are grouped by `dedup_key`. Groups whose copies disagree on
     the label are dropped (we can't know which label is right); otherwise one copy is kept.
  2. Remaining near-duplicates (TF-IDF cosine >= NEAR_DUP_THRESHOLD) are linked into groups with
     union-find, and the split is done with StratifiedGroupKFold so a group never straddles
     train and test.
  3. After splitting, `leakage_audit` reports how many test rows still have a close train neighbour.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import StratifiedGroupKFold

from app.ml.preprocessing import clean_text, dedup_key, ticket_text
from ml_training.download_data import RAW_DIR

SEED = 42
TEST_FOLDS = 5  # 1 of 5 folds held out -> ~20% test
# 0.8 (not 0.9): the ticket set is synthetic and contains paraphrase families. At 0.9, test rows with a
# >=0.8-similar train row scored far higher (category macro-F1 0.82 vs 0.31 for novel rows), inflating
# the headline. At 0.8 the largest group is 9 rows, so grouping stays practical.
NEAR_DUP_THRESHOLD = 0.80

TICKET_FILE = "aa_dataset-tickets-multi-lang-5-2-50-version.csv"
SENTIMENT_FILE = "Tweets.csv"
SENTIMENT_MIN_CONFIDENCE = 0.6

# Dataset labels -> app labels. Only labels present here are kept; anything else is reported and dropped.
PRIORITY_MAP = {"low": "low", "medium": "medium", "high": "high", "critical": "high"}


@dataclass
class Split:
    task: str
    train: pd.DataFrame
    test: pd.DataFrame
    stats: dict = field(default_factory=dict)


def _union_find_groups(X: csr_matrix, threshold: float, chunk: int = 500) -> np.ndarray:
    n = X.shape[0]
    parent = np.arange(n)

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for start in range(0, n, chunk):
        sims = (X[start : start + chunk] @ X.T).tocoo()
        mask = (sims.data >= threshold) & (sims.row + start < sims.col)
        for r, c in zip(sims.row[mask] + start, sims.col[mask], strict=True):
            ra, rb = find(r), find(c)
            if ra != rb:
                parent[rb] = ra
    return np.array([find(i) for i in range(n)])


def _dedup(df: pd.DataFrame, label: str, stats: dict) -> pd.DataFrame:
    df = df.assign(_key=df["text"].map(dedup_key))
    n_labels = df.groupby("_key")[label].transform("nunique")
    conflicting = df[n_labels > 1]
    stats["rows_in"] = int(len(df))
    stats["dropped_conflicting_duplicate_rows"] = int(len(conflicting))
    stats["dropped_conflicting_duplicate_groups"] = int(conflicting["_key"].nunique())
    df = df[n_labels == 1]
    before = len(df)
    df = df.drop_duplicates("_key")
    stats["dropped_redundant_duplicate_rows"] = int(before - len(df))
    return df.drop(columns="_key").reset_index(drop=True)


def _group_split(df: pd.DataFrame, label: str, task: str, stats: dict) -> Split:
    # Stop words / very common terms removed only to keep the similarity product sparse.
    X = TfidfVectorizer(sublinear_tf=True, stop_words="english", max_df=0.5).fit_transform(df["clean"])
    groups = _union_find_groups(X, NEAR_DUP_THRESHOLD)
    stats["near_duplicate_groups_size_gt_1"] = int((pd.Series(groups).value_counts() > 1).sum())
    stats["rows_in_near_duplicate_groups"] = int(pd.Series(groups).map(pd.Series(groups).value_counts()).gt(1).sum())

    sgkf = StratifiedGroupKFold(n_splits=TEST_FOLDS, shuffle=True, random_state=SEED)
    train_idx, test_idx = next(sgkf.split(df, df[label], groups))
    df = df.assign(group=groups)
    train, test = df.iloc[train_idx].reset_index(drop=True), df.iloc[test_idx].reset_index(drop=True)
    assert not set(train["group"]) & set(test["group"]), "group leaked across split"
    stats["rows_train"], stats["rows_test"] = int(len(train)), int(len(test))
    stats["label_distribution_train"] = train[label].value_counts().to_dict()
    stats["label_distribution_test"] = test[label].value_counts().to_dict()
    stats["leakage_audit"] = leakage_audit(train["clean"], test["clean"])
    return Split(task=task, train=train, test=test, stats=stats)


def leakage_audit(train_text: pd.Series, test_text: pd.Series) -> dict:
    """For each test row, max cosine similarity to any train row (word TF-IDF fitted on train)."""
    vec = TfidfVectorizer(sublinear_tf=True, stop_words="english", max_df=0.5).fit(train_text)
    A, B = vec.transform(test_text), vec.transform(train_text)
    best = np.zeros(A.shape[0])
    for s in range(0, A.shape[0], 500):
        best[s : s + 500] = (A[s : s + 500] @ B.T).max(axis=1).toarray().ravel()
    return {
        "test_rows": int(len(best)),
        "max_sim_ge_0.9": int((best >= 0.9).sum()),
        "max_sim_ge_0.8": int((best >= 0.8).sum()),
        "max_sim_ge_0.7": int((best >= 0.7).sum()),
        "median_max_sim": round(float(np.median(best)), 3),
    }


def load_tickets() -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(RAW_DIR / TICKET_FILE)
    info = {"file": TICKET_FILE, "rows_raw": int(len(raw))}
    df = raw[raw["language"] == "en"].copy()
    info["rows_english"] = int(len(df))
    df = df.dropna(subset=["body", "queue", "priority"])
    info["rows_after_dropna"] = int(len(df))
    df["text"] = df["subject"].fillna("") + " . " + df["body"]
    df["clean"] = [ticket_text(s, b) for s, b in zip(df["subject"], df["body"], strict=True)]
    df["priority_raw"] = df["priority"].astype(str).str.strip().str.lower()
    unmapped = sorted(set(df["priority_raw"]) - set(PRIORITY_MAP))
    info["priority_unmapped_values_dropped"] = unmapped
    df = df[df["priority_raw"].isin(PRIORITY_MAP)]
    df["priority_label"] = df["priority_raw"].map(PRIORITY_MAP)
    df["category_label"] = df["queue"].astype(str).str.strip()
    df = df[df["clean"].str.len() > 0]
    return df[["text", "clean", "category_label", "priority_label"]].reset_index(drop=True), info


def load_sentiment() -> tuple[pd.DataFrame, dict]:
    raw = pd.read_csv(RAW_DIR / SENTIMENT_FILE)
    info = {"file": SENTIMENT_FILE, "rows_raw": int(len(raw)), "min_annotator_confidence": SENTIMENT_MIN_CONFIDENCE}
    df = raw[raw["airline_sentiment_confidence"] >= SENTIMENT_MIN_CONFIDENCE].copy()
    info["rows_after_confidence_filter"] = int(len(df))
    df["clean"] = df["text"].map(clean_text)
    df = df[df["clean"].str.len() > 0]
    df["sentiment_label"] = df["airline_sentiment"]
    return df[["text", "clean", "sentiment_label"]].reset_index(drop=True), info


def make_splits() -> dict[str, Split]:
    tickets, t_info = load_tickets()
    sentiment, s_info = load_sentiment()
    splits = {}
    for task, df, label, info in (
        ("category", tickets, "category_label", t_info),
        ("priority", tickets, "priority_label", t_info),
        ("sentiment", sentiment, "sentiment_label", s_info),
    ):
        stats = {"source": dict(info)}
        d = _dedup(df, label, stats)
        splits[task] = _group_split(d, label, task, stats)
    return splits

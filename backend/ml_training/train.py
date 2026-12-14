"""Train category, priority and sentiment models and evaluate them on the held-out split.

Usage (from backend/):  python -m ml_training.train

Outputs (backend/artifacts/):
  category.joblib, priority.joblib, sentiment.joblib  full sklearn Pipelines (TF-IDF vectorizer + classifier)
  metrics.json                                        held-out metrics, CV results, data stats
  metadata.json                                       version, labels, data hashes, library versions
"""

import json
import platform
import time
from datetime import UTC, datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold
from sklearn.pipeline import Pipeline

from ml_training.download_data import RAW_DIR
from ml_training.prepare_data import SEED, Split, make_splits

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "artifacts"
LABEL_COL = {"category": "category_label", "priority": "priority_label", "sentiment": "sentiment_label"}

PARAM_GRID = {
    "tfidf__ngram_range": [(1, 1), (1, 2)],
    # Regularization strength. sklearn >= 1.10 uses alpha = 1/C (C is deprecated); same models as C in {0.5,1,2,4}.
    "clf__alpha": [2.0, 1.0, 0.5, 0.25],
}


def build_pipeline() -> Pipeline:
    return Pipeline(
        [
            ("tfidf", TfidfVectorizer(sublinear_tf=True, min_df=2, max_df=0.9, strip_accents="unicode")),
            ("clf", LogisticRegression(class_weight="balanced", max_iter=3000, random_state=SEED)),
        ]
    )


def evaluate(y_true: pd.Series, y_pred: np.ndarray, labels: list[str]) -> dict:
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", labels=labels)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, average="weighted", labels=labels)), 4),
        "per_class": {
            k: {m: round(float(v), 4) if m != "support" else int(v) for m, v in d.items()}
            for k, d in classification_report(y_true, y_pred, labels=labels, output_dict=True, zero_division=0).items()
            if k in labels
        },
        "confusion_matrix": {"labels": labels, "rows_true_cols_pred": confusion_matrix(y_true, y_pred, labels=labels).tolist()},
    }


def similarity_buckets(split: Split, y_pred: np.ndarray, label: str) -> list[dict]:
    """Macro-F1 by how similar each test row is to its nearest training row (optimism check)."""
    vec = TfidfVectorizer(sublinear_tf=True, stop_words="english", max_df=0.5).fit(split.train["clean"])
    A, B = vec.transform(split.test["clean"]), vec.transform(split.train["clean"])
    best = np.concatenate([(A[s : s + 500] @ B.T).max(axis=1).toarray().ravel() for s in range(0, A.shape[0], 500)])
    out = []
    for lo, hi in ((0.0, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 1.01)):
        m = (best >= lo) & (best < hi)
        if m.sum() == 0:
            continue
        y = split.test[label][m]
        out.append({
            "nearest_train_similarity": f"[{lo}, {min(hi, 1.0)})",
            "rows": int(m.sum()),
            "accuracy": round(float(accuracy_score(y, y_pred[m])), 4),
            "macro_f1": round(float(f1_score(y, y_pred[m], average="macro")), 4),
        })
    return out


def train_task(task: str, split: Split) -> tuple[Pipeline, dict]:
    label = LABEL_COL[task]
    X_tr, y_tr = split.train["clean"], split.train[label]
    X_te, y_te = split.test["clean"], split.test[label]
    labels = sorted(y_tr.unique())

    cv = StratifiedGroupKFold(n_splits=3, shuffle=True, random_state=SEED)
    search = GridSearchCV(build_pipeline(), PARAM_GRID, scoring="f1_macro", cv=cv, n_jobs=-1, refit=True)
    t0 = time.time()
    search.fit(X_tr, y_tr, groups=split.train["group"])
    model: Pipeline = search.best_estimator_
    y_pred = model.predict(X_te)

    baselines = {}
    for name, strategy in (("majority_class", "most_frequent"), ("stratified_random", "stratified")):
        d = DummyClassifier(strategy=strategy, random_state=SEED).fit(X_tr, y_tr)
        p = d.predict(X_te)
        baselines[name] = {"accuracy": round(float(accuracy_score(y_te, p)), 4),
                           "macro_f1": round(float(f1_score(y_te, p, average="macro", labels=labels)), 4)}

    metrics = {
        "prediction_source": "trained_model",
        "model": "TfidfVectorizer + LogisticRegression(class_weight='balanced')",
        "best_params": {k: list(v) if isinstance(v, tuple) else v for k, v in search.best_params_.items()},
        "cv_macro_f1_mean": round(float(search.best_score_), 4),
        "cv_macro_f1_std": round(float(search.cv_results_["std_test_score"][search.best_index_]), 4),
        "train_seconds": round(time.time() - t0, 1),
        "vocabulary_size": len(model.named_steps["tfidf"].vocabulary_),
        "held_out": evaluate(y_te, y_pred, labels),
        "baselines_held_out": baselines,
        "held_out_by_train_similarity": similarity_buckets(split, y_pred, label),
        "data": split.stats,
    }
    return model, metrics


def main() -> None:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    started = datetime.now(UTC)
    splits = make_splits()

    all_metrics, labels = {}, {}
    for task in ("category", "priority", "sentiment"):
        print(f"training {task} ...", flush=True)
        model, metrics = train_task(task, splits[task])
        joblib.dump(model, ARTIFACTS_DIR / f"{task}.joblib")
        all_metrics[task] = metrics
        labels[task] = [str(c) for c in model.classes_]
        h = metrics["held_out"]
        print(f"  held-out macro-F1={h['macro_f1']:.4f} acc={h['accuracy']:.4f} "
              f"(majority baseline macro-F1={metrics['baselines_held_out']['majority_class']['macro_f1']:.4f})")

    # Sentiment model applied to ticket text: there are NO ticket sentiment labels, so this is a
    # distribution only, not an accuracy measure.
    sent = joblib.load(ARTIFACTS_DIR / "sentiment.joblib")
    ticket_test = splits["category"].test
    dist = pd.Series(sent.predict(ticket_test["clean"])).value_counts(normalize=True).round(4).to_dict()
    all_metrics["sentiment"]["unvalidated_prediction_distribution_on_ticket_test_set"] = dist

    manifest = json.loads((RAW_DIR / "manifest.json").read_text())
    version = started.strftime("%Y%m%d-%H%M%S")
    metadata = {
        "model_version": version,
        "trained_at": started.isoformat(),
        "seed": SEED,
        "labels": labels,
        "prediction_source": "trained_model",
        "datasets": manifest,
        "python": platform.python_version(),
        "sklearn": sklearn.__version__,
        "numpy": np.__version__,
        "pandas": pd.__version__,
    }
    (ARTIFACTS_DIR / "metrics.json").write_text(json.dumps({"model_version": version, **all_metrics}, indent=2))
    (ARTIFACTS_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2))
    print(f"saved artifacts to {ARTIFACTS_DIR} (model_version={version})")


if __name__ == "__main__":
    main()

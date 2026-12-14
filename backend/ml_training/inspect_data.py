"""Inspect the raw datasets before any training decisions are made.

Usage (from backend/):  python -m ml_training.inspect_data  > ml_training/reports/data_inspection.txt
"""

import pandas as pd

from app.ml.preprocessing import dedup_key
from ml_training.download_data import RAW_DIR

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 30)
pd.set_option("display.max_colwidth", 120)


def header(t: str) -> None:
    print("\n" + "=" * 100 + f"\n{t}\n" + "=" * 100)


def overview(df: pd.DataFrame) -> None:
    print(f"shape: {df.shape}")
    print("\ncolumns / dtype / missing:")
    print(pd.DataFrame({"dtype": df.dtypes.astype(str), "missing": df.isna().sum(), "missing_%": (df.isna().mean() * 100).round(2)}))


def dist(s: pd.Series, title: str) -> None:
    vc = s.value_counts(dropna=False)
    print(f"\n{title}:")
    print(pd.DataFrame({"count": vc, "%": (vc / vc.sum() * 100).round(2)}))


def dup_report(df: pd.DataFrame, text: pd.Series, label_cols: list[str]) -> None:
    exact = text.duplicated(keep=False)
    key = text.map(dedup_key)
    near = key.duplicated(keep=False)
    print(f"\nexact-duplicate texts:      {int(exact.sum()):>6} rows in {text[exact].nunique()} groups")
    print(f"normalized-duplicate texts: {int(near.sum()):>6} rows in {key[near].nunique()} groups  "
          "(lowercase, punctuation/numbers/whitespace collapsed)")
    tmp = df.assign(_k=key)
    for col in label_cols:
        conflicting = tmp[near].groupby("_k")[col].nunique()
        print(f"  groups with CONFLICTING '{col}' labels: {int((conflicting > 1).sum())}")


def tickets(file: str) -> None:
    header(f"TICKETS: {file}")
    df = pd.read_csv(RAW_DIR / file)
    overview(df)
    dist(df["language"], "language")
    en = df[df["language"] == "en"].copy()
    print(f"\nEnglish rows: {len(en)}")
    dist(en["queue"], "queue (EN)")
    dist(en["priority"], "priority (EN)")
    if "type" in en:
        dist(en["type"], "type (EN)")
    if "business_type" in en:
        dist(en["business_type"], "business_type (EN)")
    print("\nqueue x priority (EN, row %):")
    print((pd.crosstab(en["queue"], en["priority"], normalize="index") * 100).round(1))
    text = en["subject"].fillna("") + " " + en["body"].fillna("")
    print("\ntext length (chars, EN):")
    print(text.str.len().describe().round(0))
    dup_report(en, text, ["queue", "priority"])
    print("\nSAMPLES (EN, random_state=0):")
    for _, r in en.sample(5, random_state=0).iterrows():
        print(f"\n--- queue={r['queue']} | priority={r['priority']} | type={r.get('type')}")
        print(f"subject: {r['subject']}")
        print(f"body:    {str(r['body'])[:400]}")


def airline() -> None:
    header("AIRLINE SENTIMENT: Tweets.csv")
    df = pd.read_csv(RAW_DIR / "Tweets.csv")
    overview(df)
    dist(df["airline_sentiment"], "airline_sentiment")
    print("\nairline_sentiment_confidence:")
    print(df["airline_sentiment_confidence"].describe().round(3))
    for thr in (0.5, 0.6, 0.7, 1.0):
        print(f"  rows with confidence >= {thr}: {(df['airline_sentiment_confidence'] >= thr).sum()}")
    dist(df["negativereason"], "negativereason")
    dist(df["airline"], "airline")
    print("\ntext length (chars):")
    print(df["text"].str.len().describe().round(0))
    dup_report(df, df["text"], ["airline_sentiment"])
    print(f"\nretweets (text starts with 'RT @'): {df['text'].str.startswith('RT @').sum()}")
    print("\nSAMPLES (random_state=0):")
    for _, r in df.sample(8, random_state=0).iterrows():
        print(f"  [{r['airline_sentiment']:8} conf={r['airline_sentiment_confidence']:.2f}] {r['text']}")


if __name__ == "__main__":
    tickets("aa_dataset-tickets-multi-lang-5-2-50-version.csv")
    airline()

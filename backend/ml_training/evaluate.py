"""Reload the saved models, rebuild the same held-out split, recompute metrics and check they match
metrics.json (proves the artifacts + split are reproducible). Writes a readable report.

Usage (from backend/):  python -m ml_training.evaluate
"""

import json
import sys

import joblib

from ml_training.prepare_data import make_splits
from ml_training.train import ARTIFACTS_DIR, LABEL_COL, evaluate

REPORT = ARTIFACTS_DIR.parent / "ml_training" / "reports" / "evaluation_report.md"


def fmt_cm(cm: dict) -> str:
    labels = cm["labels"]
    short = [lab[:12] for lab in labels]
    w = max(len(s) for s in short) + 2
    lines = ["true \\ pred".ljust(w) + "".join(s.rjust(w) for s in short)]
    for s, row in zip(short, cm["rows_true_cols_pred"], strict=True):
        lines.append(s.ljust(w) + "".join(str(v).rjust(w) for v in row))
    return "\n".join(lines)


def main() -> int:
    saved = json.loads((ARTIFACTS_DIR / "metrics.json").read_text())
    splits = make_splits()
    out = [f"# Held-out evaluation (model_version {saved['model_version']})\n"]
    ok = True
    for task, label in LABEL_COL.items():
        model = joblib.load(ARTIFACTS_DIR / f"{task}.joblib")
        test = splits[task].test
        got = evaluate(test[label], model.predict(test["clean"]), list(model.classes_))
        exp = saved[task]["held_out"]
        match = got["macro_f1"] == exp["macro_f1"] and got["confusion_matrix"] == exp["confusion_matrix"]
        ok &= match
        s = saved[task]
        out.append(f"## {task}  ({'reproduced OK' if match else 'MISMATCH vs metrics.json'})\n")
        out.append(f"- model: {s['model']}, best params {s['best_params']}")
        out.append(f"- test rows: {len(test)} | accuracy **{got['accuracy']:.4f}** | macro-F1 **{got['macro_f1']:.4f}** "
                   f"| weighted-F1 {got['weighted_f1']:.4f}")
        out.append(f"- CV macro-F1 (train, 3-fold grouped): {s['cv_macro_f1_mean']:.4f} ± {s['cv_macro_f1_std']:.4f}")
        b = s["baselines_held_out"]
        out.append(f"- baselines: majority macro-F1 {b['majority_class']['macro_f1']:.4f}, "
                   f"stratified-random macro-F1 {b['stratified_random']['macro_f1']:.4f}\n")
        out.append("| class | precision | recall | F1 | support |\n|---|---|---|---|---|")
        for c, m in got["per_class"].items():
            out.append(f"| {c} | {m['precision']:.3f} | {m['recall']:.3f} | {m['f1-score']:.3f} | {m['support']} |")
        out.append("\nConfusion matrix (rows = true, columns = predicted):\n```\n" + fmt_cm(got["confusion_matrix"]) + "\n```")
        out.append("\nBy similarity of each test row to its nearest training row:\n")
        out.append("| nearest-train similarity | rows | accuracy | macro-F1 |\n|---|---|---|---|")
        for r in s["held_out_by_train_similarity"]:
            out.append(f"| {r['nearest_train_similarity']} | {r['rows']} | {r['accuracy']:.4f} | {r['macro_f1']:.4f} |")
        if "unvalidated_prediction_distribution_on_ticket_test_set" in s:
            out.append("\nSentiment predicted on ticket text (**no ground truth; distribution only**): "
                       f"{s['unvalidated_prediction_distribution_on_ticket_test_set']}")
        out.append("")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))
    print(f"\nreport written to {REPORT}")
    print("REPRODUCIBILITY CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

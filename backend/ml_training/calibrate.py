"""Calibration analysis and evidence-based uncertainty thresholds. Does NOT retrain or modify models.

Data: the existing held-out test split (never seen in training) is divided, by near-duplicate group and
stratified by label (seed 42), into:
  - a VALIDATION half: used to measure calibration and select the threshold;
  - a CHECK half: untouched during selection, used only to confirm the threshold generalizes.

Threshold rule (no invented target): treat "prediction is correct" as the positive class and the model's
top-class probability as a score. The threshold is the point on that ROC curve maximizing Youden's
J = TPR - FPR, i.e. the confidence value that best separates correct from incorrect predictions.
Predictions with top probability below it are flagged `uncertain`.

Usage (from backend/):  python -m ml_training.calibrate
Writes: artifacts/thresholds.json, ml_training/reports/calibration_report.md
"""

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedGroupKFold

from ml_training.prepare_data import SEED, make_splits
from ml_training.train import ARTIFACTS_DIR, LABEL_COL

REPORT = ARTIFACTS_DIR.parent / "ml_training" / "reports" / "calibration_report.md"
N_BINS = 10


def reliability(conf: np.ndarray, correct: np.ndarray) -> tuple[float, list[dict]]:
    """Expected calibration error (equal-width bins on top-class probability) + per-bin table."""
    edges = np.linspace(0.0, 1.0, N_BINS + 1)
    ece, rows = 0.0, []
    for lo, hi in zip(edges[:-1], edges[1:], strict=True):
        m = (conf >= lo) & ((conf < hi) if hi < 1.0 else (conf <= hi))
        if not m.any():
            continue
        acc, mc = float(correct[m].mean()), float(conf[m].mean())
        ece += m.mean() * abs(acc - mc)
        rows.append({"bin": f"[{lo:.1f}, {hi:.1f})", "rows": int(m.sum()), "mean_confidence": round(mc, 3), "accuracy": round(acc, 3)})
    return round(float(ece), 4), rows


def brier(proba: np.ndarray, y: np.ndarray, classes: np.ndarray) -> float:
    onehot = (y[:, None] == classes[None, :]).astype(float)
    return round(float(((proba - onehot) ** 2).sum(axis=1).mean()), 4)


def split_stats(conf: np.ndarray, correct: np.ndarray, t: float) -> dict:
    hi = conf >= t
    return {
        "rows": int(len(conf)),
        "coverage_confident": round(float(hi.mean()), 4),
        "accuracy_confident": round(float(correct[hi].mean()), 4) if hi.any() else None,
        "accuracy_uncertain": round(float(correct[~hi].mean()), 4) if (~hi).any() else None,
        "accuracy_all": round(float(correct.mean()), 4),
    }


def main() -> None:
    splits = make_splits()
    meta = json.loads((ARTIFACTS_DIR / "metadata.json").read_text())
    out, thresholds = [f"# Calibration & uncertainty thresholds (model_version {meta['model_version']})\n",
                       "Models were **not retrained**. Data = existing held-out test split, divided by near-duplicate "
                       "group into a validation half (threshold selection) and a check half (confirmation only).\n"], {}

    for task, label in LABEL_COL.items():
        model = joblib.load(ARTIFACTS_DIR / f"{task}.joblib")
        test = splits[task].test
        sgkf = StratifiedGroupKFold(n_splits=2, shuffle=True, random_state=SEED)
        val_idx, chk_idx = next(sgkf.split(test, test[label], test["group"]))

        res = {}
        for name, idx in (("validation", val_idx), ("check", chk_idx)):
            part = test.iloc[idx]
            proba = model.predict_proba(part["clean"])
            pred = model.classes_[proba.argmax(axis=1)]
            y = part[label].to_numpy()
            res[name] = {"conf": proba.max(axis=1), "correct": (pred == y).astype(int), "proba": proba, "y": y}

        v = res["validation"]
        fpr, tpr, thr = roc_curve(v["correct"], v["conf"])
        finite = np.isfinite(thr)
        j = np.where(finite, tpr - fpr, -np.inf)
        best = int(np.argmax(j))
        t = round(float(thr[best]), 4)
        auroc = round(float(roc_auc_score(v["correct"], v["conf"])), 4)
        ece_v, rel_v = reliability(v["conf"], v["correct"])
        ece_c, _ = reliability(res["check"]["conf"], res["check"]["correct"])

        info = {
            "threshold": t,
            "method": "Youden's J on ROC(correct vs top-class probability), validation half of held-out split",
            "youden_j": round(float(j[best]), 4),
            "validation_tpr_at_threshold": round(float(tpr[best]), 4),
            "validation_fpr_at_threshold": round(float(fpr[best]), 4),
            "auroc_confidence_vs_correctness": auroc,
            "ece_validation": ece_v,
            "ece_check": ece_c,
            "brier_validation": brier(v["proba"], v["y"], model.classes_),
            "mean_confidence_validation": round(float(v["conf"].mean()), 4),
            "accuracy_validation": round(float(v["correct"].mean()), 4),
            "validation": split_stats(v["conf"], v["correct"], t),
            "check": split_stats(res["check"]["conf"], res["check"]["correct"], t),
            "random_chance_top1": round(1 / len(model.classes_), 4),
            "domain": "airline tweets (NOT validated on support tickets)" if task == "sentiment"
                      else "synthetic IT/software support tickets",
        }
        thresholds[task] = info

        gap = info["mean_confidence_validation"] - info["accuracy_validation"]
        verdict = "over-confident" if gap > 0.02 else "under-confident" if gap < -0.02 else "roughly calibrated"
        out.append(f"## {task}\n")
        out.append(f"- domain: {info['domain']}")
        out.append(f"- mean top-class probability {info['mean_confidence_validation']:.3f} vs accuracy "
                   f"{info['accuracy_validation']:.3f} -> **{verdict}** (ECE {ece_v:.3f} validation / {ece_c:.3f} check, "
                   f"Brier {info['brier_validation']:.3f})")
        out.append(f"- confidence separates correct from wrong predictions with AUROC **{auroc:.3f}** (0.5 = no signal)")
        out.append(f"- **selected threshold {t:.4f}** (Youden J {info['youden_j']:.3f}: TPR {info['validation_tpr_at_threshold']:.3f}, "
                   f"FPR {info['validation_fpr_at_threshold']:.3f})\n")
        out.append("| split | rows | share flagged confident | accuracy (confident) | accuracy (uncertain) | accuracy (all) |\n|---|---|---|---|---|---|")
        for name in ("validation", "check"):
            s = info[name]
            out.append(f"| {name} | {s['rows']} | {s['coverage_confident']:.3f} | {s['accuracy_confident']} | {s['accuracy_uncertain']} | {s['accuracy_all']} |")
        out.append("\nReliability (validation half):\n\n| top-prob bin | rows | mean confidence | accuracy |\n|---|---|---|---|")
        out.extend(f"| {r['bin']} | {r['rows']} | {r['mean_confidence']} | {r['accuracy']} |" for r in rel_v)
        out.append("")

    thresholds["_meta"] = {"model_version": meta["model_version"], "seed": SEED,
                           "note": "Thresholds flag predictions as uncertain; predictions are recommendations only."}
    (ARTIFACTS_DIR / "thresholds.json").write_text(json.dumps(thresholds, indent=2))
    REPORT.write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))
    print(f"wrote {ARTIFACTS_DIR / 'thresholds.json'} and {REPORT}")


if __name__ == "__main__":
    pd.set_option("display.width", 200)
    main()

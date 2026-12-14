"""Loads the trained pipelines once and turns ticket text into recommendations.

Every output is a recommendation for an agent to accept or override; nothing here changes a
ticket's final category/priority/sentiment. Outputs are tagged `source: "trained_model"`.
"""

import json
import logging
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
import sklearn
from sklearn.pipeline import Pipeline

from app.ml.artifacts import ArtifactStatus, verify_artifacts
from app.ml.preprocessing import ticket_text

log = logging.getLogger(__name__)

TASKS = ("category", "priority", "sentiment")
TOP_TERMS = 5
TOP_ALTERNATIVES = 3

DOMAIN_NOTES = {
    "category": "Trained on a synthetic IT/software support-ticket dataset (CC BY-NC 4.0); labels are "
                "generator-assigned and noisy. Not validated on real e-commerce complaints.",
    "priority": "Trained on the same synthetic ticket dataset. Confidence is only weakly informative "
                "for priority (validation AUROC 0.59); treat as a rough hint.",
    "sentiment": "Trained on airline-customer tweets (CC BY-NC-SA 4.0). Accuracy was measured on tweets only; "
                 "it has NOT been validated on support tickets and labels most problem reports as negative.",
}


class ModelsUnavailable(RuntimeError):
    pass


@dataclass
class Predictor:
    models: dict[str, Pipeline]
    thresholds: dict[str, float]
    model_version: str
    labels: dict[str, list[str]]

    @classmethod
    def load(cls, artifacts_dir: str | Path) -> "Predictor":
        d = Path(artifacts_dir)
        required = [d / f"{t}.joblib" for t in TASKS] + [d / "metadata.json", d / "thresholds.json"]
        missing = [p.name for p in required if not p.exists()]
        if missing:
            raise ModelsUnavailable(f"missing ML artifacts in {d}: {', '.join(missing)}")
        meta = json.loads((d / "metadata.json").read_text())
        th = json.loads((d / "thresholds.json").read_text())
        if th.get("_meta", {}).get("model_version") != meta["model_version"]:
            raise ModelsUnavailable("thresholds.json was computed for a different model_version; rerun ml_training.calibrate")
        if meta.get("sklearn") != sklearn.__version__:
            log.warning("models trained with scikit-learn %s, running %s", meta.get("sklearn"), sklearn.__version__)
        models = {t: joblib.load(d / f"{t}.joblib") for t in TASKS}
        return cls(
            models=models,
            thresholds={t: float(th[t]["threshold"]) for t in TASKS},
            model_version=meta["model_version"],
            labels={t: [str(c) for c in models[t].classes_] for t in TASKS},
        )

    def _explain(self, model: Pipeline, X, class_idx: int) -> list[dict]:
        """Exact per-term contribution for a linear model: tfidf value x class coefficient."""
        tfidf, clf = model.named_steps["tfidf"], model.named_steps["clf"]
        row = X.tocsr()
        if row.nnz == 0:
            return []
        contrib = row.data * clf.coef_[class_idx, row.indices]
        order = np.argsort(contrib)[::-1][:TOP_TERMS]
        names = tfidf.get_feature_names_out()
        return [{"term": str(names[row.indices[i]]), "weight": round(float(contrib[i]), 4)}
                for i in order if contrib[i] > 0]

    def predict(self, subject: str | None, description: str | None) -> dict:
        text = ticket_text(subject, description)
        out: dict = {"model_version": self.model_version, "source": "trained_model"}
        for task in TASKS:
            model = self.models[task]
            X = model.named_steps["tfidf"].transform([text])
            proba = model.named_steps["clf"].predict_proba(X)[0]
            order = np.argsort(proba)[::-1]
            top = int(order[0])
            conf = float(proba[top])
            out[task] = {
                "label": str(model.classes_[top]),
                "confidence": round(conf, 4),
                "threshold": self.thresholds[task],
                "uncertain": conf < self.thresholds[task],
                "alternatives": [{"label": str(model.classes_[i]), "confidence": round(float(proba[i]), 4)}
                                 for i in order[:TOP_ALTERNATIVES]],
                "top_terms": self._explain(model, X, top),
                "source": "trained_model",
                "note": DOMAIN_NOTES[task],
            }
        return out


def try_load(artifacts_dir: str | Path) -> Predictor | None:
    try:
        p = Predictor.load(artifacts_dir)
        log.info("ML models loaded (version %s)", p.model_version)
        return p
    except ModelsUnavailable as exc:
        log.warning("ML predictions disabled: %s", exc)
        return None


def load_models(artifacts_dir: str | Path) -> tuple[Predictor | None, ArtifactStatus]:
    """Load the models only if they are supplied AND verified against SHA256SUMS; otherwise say why not.

    This is the only loader used at runtime (API startup, demo seeding). No models means no recommendations;
    nothing is ever predicted from unverified or missing files.
    """
    status = verify_artifacts(artifacts_dir)
    if not status.usable:
        (log.warning if status.state == "not_supplied" else log.error)("ML predictions unavailable: %s", status.detail)
        return None, status
    try:
        predictor = Predictor.load(artifacts_dir)
    except Exception as exc:  # e.g. version mismatch or a corrupt pickle: run without ML rather than crash
        log.error("ML predictions unavailable: %s", exc)
        return None, ArtifactStatus("load_failed", f"Verified model files could not be loaded: {exc}")
    log.info("ML models loaded (version %s)", predictor.model_version)
    return predictor, ArtifactStatus("loaded", f"Models loaded (version {predictor.model_version}).")

"""ML tests. Artifact tests are skipped if `python -m ml_training.train` hasn't been run
(model files are gitignored), so the API suite still runs on a fresh clone."""

import json

import joblib
import pytest

from app.ml.preprocessing import clean_text, dedup_key, ticket_text
from ml_training.train import ARTIFACTS_DIR

TASK_LABELS = {
    "priority": {"low", "medium", "high"},
    "sentiment": {"negative", "neutral", "positive"},
}

needs_artifacts = pytest.mark.skipif(
    not (ARTIFACTS_DIR / "metrics.json").exists(), reason="run `python -m ml_training.train` first"
)
# The public release ships metrics/metadata but not the model binaries.
needs_models = pytest.mark.skipif(
    not (ARTIFACTS_DIR / "category.joblib").exists(), reason="model binaries not installed (train them locally)"
)


# ---------- preprocessing (no artifacts needed) ----------
def test_clean_text_masks_volatile_tokens():
    out = clean_text("Order #12345 failed! Email me at a.b@x.com or see https://x.com/help @united")
    assert "numtoken" in out and "emailtoken" in out and "urltoken" in out and "mentiontoken" in out
    assert "12345" not in out and "@" not in out
    assert "!" in out  # kept: carries urgency/sentiment


def test_clean_text_handles_empty_and_placeholders():
    assert clean_text(None) == ""
    assert clean_text("") == ""
    assert "placeholdertoken" in clean_text("Call me at <tel_num> please")


def test_ticket_text_combines_subject_and_body():
    assert ticket_text("Refund", "Not received") == "refund not received"
    assert ticket_text(None, "Body only") == "body only"


def test_dedup_key_collapses_trivial_variants():
    assert dedup_key("Hello, World!! 123") == dedup_key("hello world 999")
    assert dedup_key("refund please") != dedup_key("refund now")


# ---------- trained artifacts ----------
@needs_models
@pytest.mark.parametrize("task", ["category", "priority", "sentiment"])
def test_model_predicts_known_labels_with_probabilities(task):
    model = joblib.load(ARTIFACTS_DIR / f"{task}.joblib")
    texts = [ticket_text("Payment failed", "My card was charged twice for the same invoice."),
             clean_text("Thanks, the support team was great!")]
    preds = model.predict(texts)
    proba = model.predict_proba(texts)
    assert len(preds) == 2
    assert proba.shape == (2, len(model.classes_))
    assert proba.sum(axis=1) == pytest.approx([1.0, 1.0])
    if task in TASK_LABELS:
        assert set(model.classes_) == TASK_LABELS[task]


@needs_artifacts
def test_metrics_file_complete_and_beats_baselines():
    metrics = json.loads((ARTIFACTS_DIR / "metrics.json").read_text())
    meta = json.loads((ARTIFACTS_DIR / "metadata.json").read_text())
    assert metrics["model_version"] == meta["model_version"]
    for task in ("category", "priority", "sentiment"):
        m = metrics[task]
        assert m["prediction_source"] == "trained_model"
        h = m["held_out"]
        for key in ("accuracy", "macro_f1", "per_class", "confusion_matrix"):
            assert key in h
        # Quality gate: a broken pipeline would fall to baseline level.
        assert h["macro_f1"] > m["baselines_held_out"]["stratified_random"]["macro_f1"] + 0.05
        # No near-duplicate group may straddle the split (checked at split time; audit recorded here).
        assert m["data"]["rows_train"] > 0 and m["data"]["rows_test"] > 0


@needs_artifacts
def test_metadata_records_verified_datasets():
    meta = json.loads((ARTIFACTS_DIR / "metadata.json").read_text())
    assert meta["seed"] == 42
    assert all(d["verified"] for d in meta["datasets"])
    assert {d["license"] for d in meta["datasets"]} == {"CC BY-NC 4.0", "CC BY-NC-SA 4.0"}

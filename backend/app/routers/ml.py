import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from app.config import get_settings
from app.deps import OptionalPredictor, StaffUser
from app.ml.predictor import DOMAIN_NOTES
from app.schemas import MlInfo, PredictRequest, PredictResponse

router = APIRouter(prefix="/ml", tags=["ml"])


@router.get("/info", response_model=MlInfo, response_model_exclude_none=True)
def ml_info(_: StaffUser, predictor: OptionalPredictor, request: Request) -> MlInfo:
    """Model status, labels, thresholds and held-out metrics, so the UI can show honest context."""
    status = request.app.state.ml_status
    d = Path(get_settings().ml_artifacts_dir)
    if predictor is None:
        state, detail = status.state, status.detail
        if state == "loaded":  # models were unloaded after startup
            state, detail = "unavailable", "ML models are not loaded."
        # The category list is the training taxonomy, offered to agents as the default choices. It is
        # read from metadata.json when present; no prediction is made or implied.
        labels = None
        meta = d / "metadata.json"
        if meta.is_file():
            labels = json.loads(meta.read_text(encoding="utf-8")).get("labels")
        return MlInfo(models_loaded=False, status=state, detail=detail, labels=labels)
    metrics = json.loads((d / "metrics.json").read_text())
    thresholds = json.loads((d / "thresholds.json").read_text())
    return MlInfo(
        models_loaded=True,
        status="loaded",
        detail=status.detail if status.state == "loaded" else "ML models are loaded.",
        model_version=predictor.model_version,
        prediction_source="trained_model",
        labels=predictor.labels,
        tasks={
            t: {
                "threshold": predictor.thresholds[t],
                "held_out_macro_f1": metrics[t]["held_out"]["macro_f1"],
                "held_out_accuracy": metrics[t]["held_out"]["accuracy"],
                "evaluated_on": thresholds[t]["domain"],
                "note": DOMAIN_NOTES[t],
            }
            for t in predictor.labels
        },
    )


@router.post("/predict", response_model=PredictResponse)
def predict(payload: PredictRequest, _: StaffUser, predictor: OptionalPredictor) -> dict:
    """Analyze text without creating a ticket (recommendations only)."""
    if predictor is None:
        raise HTTPException(status_code=503, detail="ML recommendations are unavailable: models are not loaded")
    return predictor.predict(payload.subject, payload.description)

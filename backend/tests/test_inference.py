"""Phase 3: ML inference, missing artifacts, low-confidence flags and agent overrides."""

import dataclasses
import json
import shutil

import pytest

from app.config import get_settings
from app.main import app
from app.ml.predictor import ModelsUnavailable, Predictor, try_load

ARTIFACTS = get_settings().ml_artifacts_dir
has_artifacts = pytest.mark.skipif(try_load(ARTIFACTS) is None, reason="run ml_training.train + calibrate first")

BILLING = {"subject": "Charged twice for my invoice",
           "description": "My credit card was charged twice for the same invoice payment this month. Please refund."}


@pytest.fixture
def swap_predictor(client):
    """Temporarily replace the app's predictor (client fixture has already run the lifespan)."""
    original = app.state.predictor

    def _set(p):
        app.state.predictor = p
        return p

    yield _set
    app.state.predictor = original


def create(client, headers, body=BILLING):
    r = client.post("/api/v1/tickets", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


# ---------- loading / missing artifacts ----------
def test_load_fails_cleanly_on_missing_artifacts(tmp_path):
    with pytest.raises(ModelsUnavailable, match="missing ML artifacts"):
        Predictor.load(tmp_path)
    assert try_load(tmp_path) is None


@has_artifacts
def test_load_rejects_thresholds_from_other_model_version(tmp_path):
    for f in ("category.joblib", "priority.joblib", "sentiment.joblib", "metadata.json", "thresholds.json"):
        shutil.copy(f"{ARTIFACTS}/{f}", tmp_path / f)
    th = json.loads((tmp_path / "thresholds.json").read_text())
    th["_meta"]["model_version"] = "some-other-version"
    (tmp_path / "thresholds.json").write_text(json.dumps(th))
    with pytest.raises(ModelsUnavailable, match="different model_version"):
        Predictor.load(tmp_path)


def test_ticket_created_without_models(client, customer, agent, swap_predictor):
    swap_predictor(None)
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    assert t["priority"] is None and t["category"] is None
    view = client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()
    assert view["prediction_status"] == "unavailable"
    assert view["predicted_category"] is None and view["prediction_details"] is None
    assert client.post("/api/v1/ml/predict", json=BILLING, headers=agent_h).status_code == 503
    assert client.post(f"/api/v1/tickets/{t['id']}/repredict", headers=agent_h).status_code == 503
    info = client.get("/api/v1/ml/info", headers=agent_h).json()
    assert info["models_loaded"] is False and info["status"] != "loaded" and info["detail"]
    assert "tasks" not in info and "model_version" not in info
    # accepting recommendations that don't exist is refused
    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"accept_predictions": True}, headers=agent_h)
    assert r.status_code == 409


def test_prediction_failure_does_not_block_ticket(client, customer, agent, swap_predictor):
    class Broken:
        def predict(self, *_):
            raise RuntimeError("boom")

    swap_predictor(Broken())
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    assert client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()["prediction_status"] == "unavailable"


# ---------- inference ----------
@has_artifacts
def test_predictor_output_shape():
    p = Predictor.load(ARTIFACTS)
    out = p.predict(BILLING["subject"], BILLING["description"])
    assert out["source"] == "trained_model" and out["model_version"] == p.model_version
    for task in ("category", "priority", "sentiment"):
        r = out[task]
        assert r["label"] in p.labels[task]
        assert 0.0 <= r["confidence"] <= 1.0
        assert r["uncertain"] == (r["confidence"] < r["threshold"])
        assert r["alternatives"][0]["label"] == r["label"]
        assert r["source"] == "trained_model" and r["note"]
        weights = [t["weight"] for t in r["top_terms"]]
        assert weights == sorted(weights, reverse=True) and all(w > 0 for w in weights)
    assert "airline" in out["sentiment"]["note"].lower()
    assert "synthetic" in out["category"]["note"].lower()


@has_artifacts
def test_explanation_terms_come_from_ticket_text():
    p = Predictor.load(ARTIFACTS)
    out = p.predict(BILLING["subject"], BILLING["description"])
    text = (BILLING["subject"] + " " + BILLING["description"]).lower()
    for term in out["category"]["top_terms"]:
        assert all(word in text for word in term["term"].split())


@has_artifacts
def test_empty_text_still_predicts_without_explanation():
    out = Predictor.load(ARTIFACTS).predict("", "!!!")
    assert out["category"]["label"]
    assert out["category"]["top_terms"] == []


@has_artifacts
def test_ticket_creation_stores_recommendations_not_final_values(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    # customer sees no model output and no final values yet
    assert t["predicted_category"] is None and t["prediction_details"] is None and t["suggested_response"] is None
    assert t["category"] is None and t["priority"] is None and t["sentiment"] is None

    v = client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()
    assert v["prediction_status"] == "available"
    assert v["predicted_category"] and v["predicted_priority"] and v["predicted_sentiment"]
    assert 0 < v["category_confidence"] <= 1
    assert v["model_version"] == app.state.predictor.model_version
    assert v["prediction_details"]["source"] == "trained_model"
    assert v["prediction_details"]["suggested_response_source"] == "template"
    assert v["suggested_response"].startswith("Hi Alice,")
    # recommendations are not decisions
    assert v["category"] is None and v["priority"] is None and v["sentiment"] is None
    assert v["reviewed_at"] is None and v["reviewed_by"] is None


@has_artifacts
def test_ml_predict_and_info(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    assert client.post("/api/v1/ml/predict", json=BILLING, headers=cust_h).status_code == 403
    r = client.post("/api/v1/ml/predict", json=BILLING, headers=agent_h)
    assert r.status_code == 200 and r.json()["category"]["label"]
    info = client.get("/api/v1/ml/info", headers=agent_h).json()
    assert info["models_loaded"] is True
    assert len(info["labels"]["category"]) == 10
    assert "NOT validated on support tickets" in info["tasks"]["sentiment"]["evaluated_on"]


# ---------- low confidence ----------
@has_artifacts
@pytest.mark.parametrize("threshold,expected", [(1.01, True), (0.0, False)])
def test_uncertain_flag_follows_threshold(client, customer, agent, swap_predictor, threshold, expected):
    base = Predictor.load(ARTIFACTS)
    swap_predictor(dataclasses.replace(base, thresholds=dict.fromkeys(base.thresholds, threshold)))
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    d = client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()["prediction_details"]
    for task in ("category", "priority", "sentiment"):
        assert d[task]["uncertain"] is expected
        assert d[task]["threshold"] == threshold


@has_artifacts
def test_uncertain_sentiment_does_not_set_reply_tone(client, customer, agent, swap_predictor):
    base = Predictor.load(ARTIFACTS)
    swap_predictor(dataclasses.replace(base, thresholds={**base.thresholds, "sentiment": 1.01}))
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h, {"subject": "Terrible", "description": "This is awful, worst service ever, I am furious."})
    v = client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()
    assert "I'm sorry for the trouble" not in v["suggested_response"]


# ---------- agent overrides ----------
@has_artifacts
def test_agent_override_keeps_prediction_and_records_reviewer(client, customer, agent):
    _, cust_h = customer
    agent_user, agent_h = agent
    t = create(client, cust_h)
    before = client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()
    other_cat = next(c for c in app.state.predictor.labels["category"] if c != before["predicted_category"])
    other_pri = next(p for p in ("low", "medium", "high") if p != before["predicted_priority"])

    r = client.patch(f"/api/v1/tickets/{t['id']}",
                     json={"category": other_cat, "priority": other_pri, "sentiment": "neutral"}, headers=agent_h)
    assert r.status_code == 200, r.text
    after = r.json()
    assert (after["category"], after["priority"], after["sentiment"]) == (other_cat, other_pri, "neutral")
    # model recommendations untouched
    for f in ("predicted_category", "predicted_priority", "predicted_sentiment", "category_confidence", "prediction_details"):
        assert after[f] == before[f]
    assert after["reviewed_by"]["id"] == agent_user.id and after["reviewed_at"] is not None

    # the customer sees the final values but not the model output
    cust = client.get(f"/api/v1/tickets/{t['id']}", headers=cust_h).json()
    assert cust["category"] == other_cat and cust["predicted_category"] is None and cust["reviewed_by"] is None


@has_artifacts
def test_accept_predictions_with_partial_override(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    pred = client.get(f"/api/v1/tickets/{t['id']}", headers=agent_h).json()
    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"accept_predictions": True, "priority": "high"}, headers=agent_h)
    body = r.json()
    assert body["category"] == pred["predicted_category"]
    assert body["sentiment"] == pred["predicted_sentiment"]
    assert body["priority"] == "high"  # explicit value wins over the recommendation
    assert body["reviewed_at"] is not None


@has_artifacts
def test_review_queue_filter_and_status_change_is_not_a_review(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t1, t2 = create(client, cust_h), create(client, cust_h)
    # changing only status/assignment does not count as reviewing the recommendations
    client.patch(f"/api/v1/tickets/{t1['id']}", json={"status": "in_progress"}, headers=agent_h)
    assert client.get(f"/api/v1/tickets/{t1['id']}", headers=agent_h).json()["reviewed_at"] is None
    client.patch(f"/api/v1/tickets/{t2['id']}", json={"accept_predictions": True}, headers=agent_h)

    pending = client.get("/api/v1/tickets", params={"needs_review": True}, headers=agent_h).json()
    done = client.get("/api/v1/tickets", params={"needs_review": False}, headers=agent_h).json()
    assert [x["id"] for x in pending["items"]] == [t1["id"]]
    assert [x["id"] for x in done["items"]] == [t2["id"]]


@has_artifacts
def test_override_validation_and_permissions(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    url = f"/api/v1/tickets/{t['id']}"
    assert client.patch(url, json={"category": "Billing and Payments"}, headers=cust_h).status_code == 403
    assert client.patch(url, json={"priority": "urgent"}, headers=agent_h).status_code == 422
    assert client.patch(url, json={"sentiment": None}, headers=agent_h).status_code == 422
    assert client.patch(url, json={"category": "   "}, headers=agent_h).status_code == 422
    # agents may use categories outside the training taxonomy
    assert client.patch(url, json={"category": "Shipping"}, headers=agent_h).json()["category"] == "Shipping"


@has_artifacts
def test_category_override_updates_reply_template(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    r = client.patch(f"/api/v1/tickets/{t['id']}",
                     json={"category": "Returns and Exchanges", "sentiment": "neutral"}, headers=agent_h).json()
    assert "return or exchange" in r["suggested_response"]
    assert "I'm sorry for the trouble" not in r["suggested_response"]  # agent said neutral
    # unknown/agent-defined category falls back to the generic template
    r = client.patch(f"/api/v1/tickets/{t['id']}", json={"category": "Shipping"}, headers=agent_h).json()
    assert "reviewing your request" in r["suggested_response"]


@has_artifacts
def test_repredict_keeps_final_values(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t = create(client, cust_h)
    client.patch(f"/api/v1/tickets/{t['id']}", json={"category": "Shipping", "priority": "low"}, headers=agent_h)
    r = client.post(f"/api/v1/tickets/{t['id']}/repredict", headers=agent_h)
    assert r.status_code == 200
    assert r.json()["category"] == "Shipping" and r.json()["priority"] == "low"
    assert r.json()["predicted_category"] is not None
    assert "reviewing your request" in r.json()["suggested_response"]  # reply follows agent's category
    assert client.post(f"/api/v1/tickets/{t['id']}/repredict", headers=cust_h).status_code == 403

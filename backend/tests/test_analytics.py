from datetime import UTC, datetime, timedelta

import pytest

from app.database import SessionLocal
from app.main import app
from app.models import Ticket

from .test_inference import create, has_artifacts

URL = "/api/v1/analytics/summary"


def test_analytics_staff_only(client, customer):
    _, cust_h = customer
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=cust_h).status_code == 403


def test_analytics_empty_database(client, agent):
    _, h = agent
    s = client.get(URL, headers=h).json()
    assert s["total_tickets"] == 0
    assert s["by_status"] == {"open": 0, "in_progress": 0, "resolved": 0, "closed": 0}
    assert s["final"]["priority"] == {"counts": {"low": 0, "medium": 0, "high": 0}, "not_set": 0}
    assert s["final"]["category"] == {"counts": {}, "not_set": 0}
    assert s["resolution"] == {"resolved_count": 0, "avg_hours": None, "median_hours": None}
    assert len(s["created_per_day"]) == 30 and all(d["count"] == 0 for d in s["created_per_day"])


@has_artifacts
def test_analytics_counts_separate_final_from_recommended(client, customer, agent):
    _, cust_h = customer
    _, agent_h = agent
    t1, t2, _t3 = create(client, cust_h), create(client, cust_h), create(client, cust_h)
    v1 = client.get(f"/api/v1/tickets/{t1['id']}", headers=agent_h).json()
    other_cat = next(c for c in app.state.predictor.labels["category"] if c != v1["predicted_category"])

    client.patch(f"/api/v1/tickets/{t1['id']}", json={"category": other_cat, "status": "resolved"}, headers=agent_h)
    client.patch(f"/api/v1/tickets/{t2['id']}", json={"accept_predictions": True}, headers=agent_h)

    # make resolution time deterministic: ticket 1 resolved exactly 2h after creation
    with SessionLocal() as db:
        t = db.get(Ticket, t1["id"])
        t.resolved_at = t.created_at + timedelta(hours=2)
        db.commit()

    s = client.get(URL, headers=agent_h).json()
    assert s["total_tickets"] == 3
    assert s["by_status"]["resolved"] == 1 and s["by_status"]["open"] == 2
    assert s["review"] == {"reviewed": 2, "not_reviewed": 1, "with_predictions": 3}

    # final values: only what agents decided; the unreviewed ticket is "not_set"
    assert sum(s["final"]["category"]["counts"].values()) == 2
    assert s["final"]["category"]["not_set"] == 1
    assert s["final"]["category"]["counts"][other_cat] >= 1
    assert sum(s["final"]["priority"]["counts"].values()) == 1  # only t2 got a priority (via accept)
    assert s["final"]["priority"]["not_set"] == 2

    # recommendations: all three tickets
    assert sum(s["recommended"]["category"]["counts"].values()) == 3
    assert all(0 <= s["recommended"][t]["uncertain"] <= 3 for t in ("category", "priority", "sentiment"))

    # agreement: t1 overridden category, t2 kept everything
    assert s["agreement"]["category"] == {"compared": 2, "kept": 1, "overridden": 1}
    assert s["agreement"]["priority"] == {"compared": 1, "kept": 1, "overridden": 0}

    assert s["resolution"]["resolved_count"] == 1
    assert s["resolution"]["avg_hours"] == 2.0 and s["resolution"]["median_hours"] == 2.0
    today = datetime.now(UTC).date().isoformat()
    assert s["created_per_day"][-1]["date"] == today
    assert sum(d["count"] for d in s["created_per_day"]) == 3


def test_analytics_days_param(client, agent):
    _, h = agent
    assert len(client.get(URL, params={"days": 7}, headers=h).json()["created_per_day"]) == 7
    assert client.get(URL, params={"days": 0}, headers=h).status_code == 422


# ---------- Phase 5: calculations on a hand-built dataset with known answers ----------
def _details(cat_unc: bool, pri_unc: bool = False, sen_unc: bool = False) -> dict:
    return {"category": {"uncertain": cat_unc}, "priority": {"uncertain": pri_unc},
            "sentiment": {"uncertain": sen_unc}, "source": "trained_model"}


def _ticket(now, *, age_h, status="open", source="web", resolve_after_h=None, category=None, priority=None,
            predicted_category=None, cat_uncertain=False, reviewed=False):
    created = now - timedelta(hours=age_h)
    t = Ticket(subject="s" * 5, description="d" * 20, status=status, source=source, created_at=created,
               category=category, priority=priority, predicted_category=predicted_category,
               resolved_at=created + timedelta(hours=resolve_after_h) if resolve_after_h is not None else None,
               reviewed_at=created + timedelta(minutes=5) if reviewed else None)
    if predicted_category:
        t.predicted_priority, t.predicted_sentiment = "medium", "neutral"
        t.predicted_at = created + timedelta(seconds=1)
        t.prediction_details = _details(cat_uncertain)
    return t


@pytest.fixture
def known_dataset():
    now = datetime.now(UTC)
    rows = [
        # A: resolved in 4h, high, category kept (confident recommendation)
        _ticket(now, age_h=10, status="resolved", resolve_after_h=4, category="Billing and Payments", priority="high",
                predicted_category="Billing and Payments", reviewed=True),
        # B, C: category overridden Technical Support -> Returns and Exchanges (uncertain recommendations)
        _ticket(now, age_h=30, status="resolved", resolve_after_h=8, category="Returns and Exchanges", priority="high",
                predicted_category="Technical Support", cat_uncertain=True, reviewed=True),
        _ticket(now, age_h=50, status="closed", resolve_after_h=30, category="Returns and Exchanges", priority="low",
                predicted_category="Technical Support", cat_uncertain=True, reviewed=True),
        # D: new, unreviewed, has a recommendation only
        _ticket(now, age_h=2, predicted_category="Product Support"),
        # E: in progress for ~4 days, kept
        _ticket(now, age_h=100, status="in_progress", category="Product Support", priority="medium",
                predicted_category="Product Support", reviewed=True),
        # F: synthetic demo ticket, 200h old, overridden despite a confident recommendation
        _ticket(now, age_h=200, source="demo", category="IT Support", priority="medium",
                predicted_category="Billing and Payments", reviewed=True),
        # G: resolved without a priority decision or recommendation
        _ticket(now, age_h=5, status="resolved", resolve_after_h=1),
    ]
    with SessionLocal() as db:
        db.add_all(rows)
        db.commit()


def test_analytics_new_calculations_including_demo(client, agent, known_dataset):
    _, h = agent
    s = client.get(URL, params={"days": 30}, headers=h).json()
    assert s["include_demo"] is True
    assert s["by_source"] == {"web": 6, "dataset_import": 0, "demo": 1}
    assert s["total_tickets"] == 7

    assert s["resolution"] == {"resolved_count": 4, "avg_hours": 10.75, "median_hours": 6.0}
    assert s["resolution_by_priority"] == {
        "low": {"resolved_count": 1, "median_hours": 30.0},
        "medium": {"resolved_count": 0, "median_hours": None},
        "high": {"resolved_count": 2, "median_hours": 6.0},
        "not_set": {"resolved_count": 1, "median_hours": 1.0},
    }

    b = s["backlog"]
    assert b["unresolved"] == 3
    assert [x["count"] for x in b["age_buckets"]] == [1, 0, 1, 1]
    assert [x["label"] for x in b["age_buckets"]] == ["Under 1 day", "1-3 days", "3-7 days", "Over 7 days"]
    assert b["age_buckets"][-1]["max_hours"] is None
    assert 199.9 < b["oldest_hours"] < 200.5

    cat = s["agreement_by_confidence"]["category"]
    assert cat["confident"] == {"compared": 3, "kept": 2, "overridden": 1}  # A, E kept; F overridden
    assert cat["uncertain"] == {"compared": 2, "kept": 0, "overridden": 2}  # B, C
    assert s["agreement"]["category"] == {"compared": 5, "kept": 2, "overridden": 3}
    assert s["category_overrides"] == [
        {"recommended": "Technical Support", "final": "Returns and Exchanges", "count": 2},
        {"recommended": "Billing and Payments", "final": "IT Support", "count": 1},
    ]
    assert sum(d["count"] for d in s["created_per_day"]) == 7


def test_analytics_can_exclude_demo_data(client, agent, known_dataset):
    _, h = agent
    s = client.get(URL, params={"include_demo": "false"}, headers=h).json()
    assert s["include_demo"] is False
    assert s["by_source"]["demo"] == 1  # still reported, so the UI can say what was left out
    assert s["total_tickets"] == 6
    assert s["by_status"] == {"open": 1, "in_progress": 1, "resolved": 3, "closed": 1}
    assert s["backlog"]["unresolved"] == 2 and s["backlog"]["age_buckets"][-1]["count"] == 0
    assert s["agreement_by_confidence"]["category"]["confident"] == {"compared": 2, "kept": 2, "overridden": 0}
    assert s["category_overrides"] == [{"recommended": "Technical Support", "final": "Returns and Exchanges", "count": 2}]
    assert s["final"]["category"]["counts"].get("IT Support") is None
    assert s["review"] == {"reviewed": 4, "not_reviewed": 2, "with_predictions": 5}
    assert s["recommended"]["category"]["uncertain"] == 2
    assert sum(d["count"] for d in s["created_per_day"]) == 6

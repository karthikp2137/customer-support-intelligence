"""Phase 5: synthetic demo-data generation and seeding."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.database import SessionLocal
from app.demo_data import (
    CUSTOMER_NAMES,
    DEMO_EMAIL_PREFIX,
    SCENARIOS,
    generate,
)
from app.main import app
from app.models import Ticket, TicketComment, TicketSource, User
from app.schemas import TicketCreate
from app.seed_demo import DemoDataExists, demo_status, main, remove_demo, seed

from .test_inference import BILLING, create, has_artifacts

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
STATUSES = {"open", "in_progress", "resolved", "closed"}


# ---------- pure generator ----------
def test_generator_is_deterministic():
    assert generate(150, seed=42, now=NOW) == generate(150, seed=42, now=NOW)
    assert generate(150, seed=42, now=NOW) != generate(150, seed=7, now=NOW)


def test_generator_requires_timezone_aware_now():
    with pytest.raises(ValueError):
        generate(5, now=datetime(2026, 12, 14, 12, 0))


def test_generator_covers_all_labels_and_statuses():
    tickets = generate(150, seed=42, now=NOW)
    assert len(tickets) == 150
    assert {t.intended_category for t in tickets} == set(SCENARIOS)
    assert {t.intended_priority for t in tickets} == {"low", "medium", "high"}
    assert {t.intended_sentiment for t in tickets} == {"negative", "neutral", "positive"}
    assert {t.status for t in tickets} == STATUSES
    assert any(not t.reviewed for t in tickets) and any(t.reviewed for t in tickets)
    assert any(t.resolved_at for t in tickets) and any(t.resolved_at is None for t in tickets)
    # agents leave the experimental sentiment field blank on some reviews
    assert any(t.reviewed and t.final_values()["sentiment"] is None for t in tickets)


def test_generator_invariants():
    days = 60
    for t in generate(300, seed=3, now=NOW, days=days):
        TicketCreate(subject=t.subject, description=t.description)  # same limits as the public API
        assert NOW - timedelta(days=days) <= t.created_at <= NOW
        assert "{" not in t.subject + t.description  # every template slot filled
        if not t.reviewed:
            assert t.status == "open" and t.resolved_at is None and t.assignee_index is None
            assert t.final_values() == {"category": None, "priority": None, "sentiment": None}
            assert not any(c.author == "agent" for c in t.comments)
        else:
            assert t.created_at < t.reviewed_at <= NOW
            assert t.final_values()["category"] == t.intended_category
            assert t.final_values()["priority"] == t.intended_priority
        closed = t.status in ("resolved", "closed")
        assert closed == (t.resolved_at is not None) == (t.resolution is not None)
        if closed:
            assert t.reviewed_at < t.resolved_at <= NOW
        assert all(t.created_at <= c.at <= NOW for c in t.comments)
        assert [c.at for c in t.comments] == sorted(c.at for c in t.comments)


@has_artifacts
def test_scenario_categories_match_trained_label_set(client):
    assert set(SCENARIOS) == set(app.state.predictor.labels["category"])


# ---------- seeding into the database ----------
def _seed(predictor, count=40, seed_=42):
    specs = generate(count, seed=seed_, now=datetime.now(UTC))
    with SessionLocal() as db:
        return specs, seed(db, predictor, specs)


@has_artifacts
def test_seed_marks_data_and_keeps_decisions_separate_from_recommendations(client):
    predictor = app.state.predictor
    specs, result = _seed(predictor)
    assert result.tickets == 40 and result.with_predictions == 40
    assert result.reviewed == sum(s.reviewed for s in specs)

    with SessionLocal() as db:
        rows = db.scalars(select(Ticket).order_by(Ticket.created_at, Ticket.id)).all()
        assert all(t.source == TicketSource.demo for t in rows)
        users = db.scalars(select(User)).all()
        assert all(u.email.startswith(DEMO_EMAIL_PREFIX) and "(demo" in u.full_name for u in users)
        assert all(not u.is_active for u in users)

        overridden = 0
        for spec, t in zip(sorted(specs, key=lambda s: s.created_at), rows, strict=True):
            assert t.subject == spec.subject
            # recommendations = the real models on this text, not the scenario's intended labels
            p = predictor.predict(t.subject, t.description)
            assert t.predicted_category == p["category"]["label"]
            assert t.predicted_priority.value == p["priority"]["label"]
            assert t.predicted_sentiment.value == p["sentiment"]["label"]
            assert t.predicted_at == spec.created_at + timedelta(seconds=2)
            # final values = simulated agent decisions; NULL while unreviewed
            final = spec.final_values()
            assert t.category == final["category"]
            assert (t.priority.value if t.priority else None) == final["priority"]
            assert (t.sentiment.value if t.sentiment else None) == final["sentiment"]
            assert (t.reviewed_at is None) == (not spec.reviewed)
            overridden += bool(t.category and t.category != t.predicted_category)
        assert overridden > 0  # decisions really are independent of the model output


def test_seed_without_models_still_creates_decisions(client):
    specs, result = _seed(None, count=20)
    assert result.with_predictions == 0 and result.reviewed == sum(s.reviewed for s in specs)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).where(Ticket.predicted_at.is_not(None))) == 0
        assert db.scalar(select(func.count()).where(Ticket.category.is_not(None))) == result.reviewed


def test_demo_users_cannot_log_in(client):
    _seed(None, count=5)
    r = client.post("/api/v1/auth/login", data={"username": "demo-seed-customer-01@example.com", "password": "x" * 8})
    assert r.status_code == 401
    r = client.post("/api/v1/auth/login", data={"username": "demo-seed-agent-01@example.com", "password": "x" * 8})
    assert r.status_code == 401


def test_seed_refuses_duplicates(client):
    _seed(None, count=10)
    with SessionLocal() as db, pytest.raises(DemoDataExists):
        seed(db, None, generate(10, now=datetime.now(UTC)))
    with SessionLocal() as db:
        assert demo_status(db)["demo_tickets"] == 10


def test_remove_only_touches_demo_rows(client, customer, agent):
    _, cust_h = customer
    real = create(client, cust_h, BILLING)
    client.post(f"/api/v1/tickets/{real['id']}/comments", json={"body": "real comment"}, headers=cust_h)
    _seed(None, count=15)
    with SessionLocal() as db:
        assert demo_status(db) == {"demo_tickets": 15, "demo_users": len(CUSTOMER_NAMES) + 3,
                                   "other_tickets": 1, "other_users": 2}
        assert remove_demo(db) == (15, len(CUSTOMER_NAMES) + 3)
        assert demo_status(db) == {"demo_tickets": 0, "demo_users": 0, "other_tickets": 1, "other_users": 2}
        assert db.scalar(select(func.count()).select_from(TicketComment)) == 1  # demo comments cascaded
    assert client.get(f"/api/v1/tickets/{real['id']}", headers=cust_h).status_code == 200


def test_cli_is_idempotent_and_reset_replaces(client, customer, capsys):
    _, cust_h = customer
    create(client, cust_h, BILLING)

    def counts():
        with SessionLocal() as db:
            return demo_status(db)

    assert main(["--count", "6"]) == 0 and counts()["demo_tickets"] == 6
    assert main(["--count", "6"]) == 0 and counts()["demo_tickets"] == 6  # second run: no duplicates
    assert "already present; nothing changed" in capsys.readouterr().out
    assert main(["--reset", "--count", "9"]) == 0 and counts()["demo_tickets"] == 9
    assert main(["--status"]) == 0 and counts()["demo_tickets"] == 9
    assert main(["--remove"]) == 0
    assert counts() == {"demo_tickets": 0, "demo_users": 0, "other_tickets": 1, "other_users": 1}


def test_demo_tickets_visible_to_staff_with_source(client, agent):
    _, h = agent
    _seed(None, count=8)
    items = client.get("/api/v1/tickets", params={"limit": 100}, headers=h).json()["items"]
    assert len(items) == 8 and {i["source"] for i in items} == {"demo"}
    assert all("(demo)" in i["customer"]["full_name"] for i in items)

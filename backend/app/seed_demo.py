"""Load, replace or remove SYNTHETIC demo tickets (see app/demo_data.py).

Usage (from backend/):
    python -m app.seed_demo                  # add demo data; refuses if demo tickets already exist
    python -m app.seed_demo --reset          # remove existing demo data, then add it again
    python -m app.seed_demo --remove         # remove demo data only
    python -m app.seed_demo --status         # show what is there, change nothing

Only rows marked as demo are ever touched: tickets with source = "demo" (their comments cascade) and users whose
email starts with the reserved `demo-seed-` prefix. Real tickets and accounts are left alone.

Model recommendations are produced by the real trained models (the same `apply_predictions` used for new tickets).
Agent decisions are simulated from the labels each scenario was written with, applied the way the API applies an
agent review. Demo users are inactive and have no usable password: they cannot log in.
"""

import argparse
import sys
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import SessionLocal
from app.demo_data import (
    AGENT_NAMES,
    CUSTOMER_NAMES,
    DEMO_EMAIL_DOMAIN,
    DEMO_EMAIL_PREFIX,
    DemoTicket,
    agent_name,
    customer_name,
    demo_email,
    generate,
)
from app.ml.predictor import Predictor, load_models
from app.models import Priority, Role, Sentiment, Ticket, TicketComment, TicketSource, TicketStatus, User
from app.routers.tickets import apply_predictions, refresh_suggested_response

IS_DEMO_TICKET = Ticket.source == TicketSource.demo
IS_DEMO_USER = User.email.like(f"{DEMO_EMAIL_PREFIX}%@{DEMO_EMAIL_DOMAIN}")
# Not a bcrypt hash, so verify_password() is always False: demo accounts can never log in (and are inactive too).
NO_LOGIN_HASH = "!demo-account-login-disabled"


class DemoDataExists(RuntimeError):
    pass


@dataclass
class SeedResult:
    tickets: int
    users: int
    comments: int
    with_predictions: int
    reviewed: int


def demo_status(db: Session) -> dict[str, int]:
    return {
        "demo_tickets": db.scalar(select(func.count()).where(IS_DEMO_TICKET)) or 0,
        "demo_users": db.scalar(select(func.count()).where(IS_DEMO_USER)) or 0,
        "other_tickets": db.scalar(select(func.count()).where(~IS_DEMO_TICKET)) or 0,
        "other_users": db.scalar(select(func.count()).where(~IS_DEMO_USER)) or 0,
    }


def remove_demo(db: Session) -> tuple[int, int]:
    """Delete demo tickets (comments cascade in the database) and demo users. Commits."""
    tickets = db.execute(delete(Ticket).where(IS_DEMO_TICKET)).rowcount
    users = db.execute(delete(User).where(IS_DEMO_USER)).rowcount
    db.commit()
    return tickets, users


def _get_or_create_user(db: Session, email: str, name: str, role: Role) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        # Inactive with an unusable password hash: demo accounts exist for display only.
        user = User(email=email, full_name=name, role=role, is_active=False, hashed_password=NO_LOGIN_HASH)
        db.add(user)
    return user


def _apply_review(ticket: Ticket, spec: DemoTicket, reviewer: User) -> None:
    """Simulated agent review, mirroring PATCH /tickets/{id}: sets final values + reviewer, regenerates the reply."""
    final = spec.final_values()
    ticket.category = final["category"]
    ticket.priority = Priority(final["priority"])
    ticket.sentiment = Sentiment(final["sentiment"]) if final["sentiment"] else None
    ticket.reviewed_by = reviewer
    ticket.reviewed_at = spec.reviewed_at
    refresh_suggested_response(ticket)


def seed(db: Session, predictor: Predictor | None, specs: list[DemoTicket]) -> SeedResult:
    """Insert `specs` as demo rows. Refuses if any demo tickets exist (no accidental duplicates). Commits."""
    existing = db.scalar(select(func.count()).where(IS_DEMO_TICKET)) or 0
    if existing:
        raise DemoDataExists(f"{existing} demo tickets already exist; use --reset to replace them")

    customers = [_get_or_create_user(db, demo_email("customer", i), customer_name(i), Role.customer)
                 for i in range(len(CUSTOMER_NAMES))]
    agents = [_get_or_create_user(db, demo_email("agent", i), agent_name(i), Role.agent)
              for i in range(len(AGENT_NAMES))]
    db.flush()

    comments = with_predictions = reviewed = 0
    for spec in specs:
        ticket = Ticket(
            source=TicketSource.demo,
            subject=spec.subject,
            description=spec.description,
            customer=customers[spec.customer_index],
            created_at=spec.created_at,
        )
        db.add(ticket)
        db.flush()

        # Recommendations: the real models on the ticket text, stored before any (simulated) review.
        apply_predictions(ticket, predictor)
        if ticket.predicted_at is not None:
            ticket.predicted_at = spec.created_at + timedelta(seconds=2)
            with_predictions += 1

        if spec.reviewed:
            _apply_review(ticket, spec, agents[spec.reviewer_index])
            reviewed += 1
        if spec.assignee_index is not None:
            ticket.assigned_agent = agents[spec.assignee_index]
        ticket.status = TicketStatus(spec.status)
        ticket.resolved_at = spec.resolved_at
        ticket.resolution = spec.resolution

        for c in spec.comments:
            author = agents[spec.assignee_index] if c.author == "agent" else customers[spec.customer_index]
            db.add(TicketComment(ticket=ticket, author=author, body=c.body, is_internal=c.is_internal, created_at=c.at))
            comments += 1
        ticket.updated_at = max([spec.created_at, *(t for t in (spec.reviewed_at, spec.resolved_at) if t),
                                 *(c.at for c in spec.comments)])

    db.commit()
    return SeedResult(tickets=len(specs), users=len(customers) + len(agents), comments=comments,
                      with_predictions=with_predictions, reviewed=reviewed)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Synthetic demo data (clearly marked as source='demo').")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--reset", action="store_true", help="replace existing demo data")
    mode.add_argument("--remove", action="store_true", help="remove demo data and exit")
    mode.add_argument("--status", action="store_true", help="show counts and exit")
    p.add_argument("--count", type=int, default=150, help="number of demo tickets (default 150)")
    p.add_argument("--days", type=int, default=60, help="spread creation dates over this many days (default 60)")
    p.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    a = p.parse_args(argv)
    if not (1 <= a.count <= 5000) or not (1 <= a.days <= 365):
        p.error("--count must be 1-5000 and --days 1-365")

    with SessionLocal() as db:
        before = demo_status(db)
        print(f"Before: {before['demo_tickets']} demo tickets, {before['demo_users']} demo users; "
              f"{before['other_tickets']} other tickets, {before['other_users']} other users (untouched).")
        if a.status:
            return 0
        if a.remove or a.reset:
            t, u = remove_demo(db)
            print(f"Removed {t} demo tickets and {u} demo users.")
            if a.remove:
                return 0
        elif before["demo_tickets"]:
            print("Demo data already present; nothing changed. Use --reset to replace it.")
            return 0

        predictor, ml_status = load_models(get_settings().ml_artifacts_dir)
        if predictor is None:
            print(f"Note: ML recommendations unavailable ({ml_status.state}); demo tickets will have no "
                  "recommendations, only simulated agent decisions.", file=sys.stderr)
        specs = generate(count=a.count, seed=a.seed, now=datetime.now(UTC), days=a.days)
        r = seed(db, predictor, specs)
        after = demo_status(db)
    print(f"Created {r.tickets} demo tickets ({r.reviewed} with simulated agent decisions, "
          f"{r.with_predictions} with model recommendations), {r.comments} comments, {r.users} demo users.")
    print(f"After: {after['demo_tickets']} demo tickets; {after['other_tickets']} other tickets unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

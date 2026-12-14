import logging
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.deps import CurrentUser, DbSession, OptionalPredictor, StaffUser, is_staff
from app.ml.predictor import Predictor
from app.models import Priority, Role, Sentiment, Ticket, TicketComment, TicketStatus, User
from app.responses import suggest_response
from app.schemas import CommentCreate, CommentOut, TicketCreate, TicketList, TicketOut, TicketUpdate

log = logging.getLogger(__name__)
router = APIRouter(prefix="/tickets", tags=["tickets"])

_STAFF_ONLY_FIELDS = (
    "prediction_status",
    "predicted_category",
    "category_confidence",
    "predicted_priority",
    "priority_confidence",
    "predicted_sentiment",
    "sentiment_confidence",
    "prediction_details",
    "suggested_response",
    "model_version",
    "predicted_at",
    "reviewed_by",
)
_REVIEW_FIELDS = ("category", "priority", "sentiment")
_CLOSED = (TicketStatus.resolved, TicketStatus.closed)


def to_out(ticket: Ticket, user: User) -> TicketOut:
    out = TicketOut.model_validate(ticket)
    if not is_staff(user):
        return out.model_copy(update=dict.fromkeys(_STAFF_ONLY_FIELDS))
    return out.model_copy(update={"prediction_status": "available" if ticket.predicted_at else "unavailable"})


def apply_predictions(ticket: Ticket, predictor: Predictor | None) -> None:
    """Store model RECOMMENDATIONS on the ticket. Never touches the final (agent-set) fields."""
    if predictor is None:
        return
    try:
        p = predictor.predict(ticket.subject, ticket.description)
    except Exception:  # a model failure must never block ticket creation
        log.exception("prediction failed for ticket %s", ticket.id)
        return
    ticket.predicted_category = p["category"]["label"]
    ticket.category_confidence = p["category"]["confidence"]
    ticket.predicted_priority = Priority(p["priority"]["label"])
    ticket.priority_confidence = p["priority"]["confidence"]
    ticket.predicted_sentiment = Sentiment(p["sentiment"]["label"])
    ticket.sentiment_confidence = p["sentiment"]["confidence"]
    ticket.model_version = p["model_version"]
    ticket.predicted_at = datetime.now(UTC)
    # Agent-set final values win; model sentiment only sets the tone when it is not flagged uncertain.
    tone = ticket.sentiment.value if ticket.sentiment else (None if p["sentiment"]["uncertain"] else p["sentiment"]["label"])
    customer_name = ticket.customer.full_name if ticket.customer else None
    ticket.suggested_response = suggest_response(ticket.category or p["category"]["label"], tone, customer_name)
    ticket.prediction_details = {
        **{t: p[t] for t in ("category", "priority", "sentiment")},
        "source": p["source"],
        "suggested_response_source": "template",
    }


def refresh_suggested_response(ticket: Ticket) -> None:
    """Re-pick the reply template from the agent's category (and agent sentiment if set)."""
    details = ticket.prediction_details or {}
    model_tone = None if details.get("sentiment", {}).get("uncertain", True) else ticket.predicted_sentiment
    tone = ticket.sentiment or model_tone
    ticket.suggested_response = suggest_response(
        ticket.category, tone.value if tone else None, ticket.customer.full_name if ticket.customer else None
    )


def get_visible_ticket(db: DbSession, ticket_id: int, user: User) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    # 404 (not 403) for other customers' tickets so ids can't be probed.
    if ticket is None or (not is_staff(user) and ticket.customer_id != user.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ticket not found")
    return ticket


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(payload: TicketCreate, user: CurrentUser, db: DbSession, predictor: OptionalPredictor) -> TicketOut:
    ticket = Ticket(subject=payload.subject, description=payload.description, customer_id=user.id)
    db.add(ticket)
    db.flush()
    db.refresh(ticket)
    apply_predictions(ticket, predictor)
    db.commit()
    db.refresh(ticket)
    return to_out(ticket, user)


@router.get("", response_model=TicketList)
def list_tickets(
    user: CurrentUser,
    db: DbSession,
    status_: TicketStatus | None = Query(default=None, alias="status"),
    priority: Priority | None = None,
    sentiment: Sentiment | None = None,
    category: str | None = None,
    assigned_to_me: bool = False,
    needs_review: bool | None = None,
    q: str | None = Query(default=None, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> TicketList:
    stmt = select(Ticket)
    if not is_staff(user):
        stmt = stmt.where(Ticket.customer_id == user.id)
    if status_:
        stmt = stmt.where(Ticket.status == status_)
    if priority:
        stmt = stmt.where(Ticket.priority == priority)
    if sentiment:
        stmt = stmt.where(Ticket.sentiment == sentiment)
    if category:
        stmt = stmt.where(Ticket.category == category)
    if assigned_to_me:
        stmt = stmt.where(Ticket.assigned_agent_id == user.id)
    if needs_review is not None:
        stmt = stmt.where(Ticket.reviewed_at.is_(None) if needs_review else Ticket.reviewed_at.is_not(None))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Ticket.subject.ilike(pattern), Ticket.description.ilike(pattern)))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.options(selectinload(Ticket.customer), selectinload(Ticket.assigned_agent), selectinload(Ticket.reviewed_by))
        .order_by(Ticket.created_at.desc(), Ticket.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return TicketList(items=[to_out(t, user) for t in rows], total=total, limit=limit, offset=offset)


@router.get("/{ticket_id}", response_model=TicketOut)
def get_ticket(ticket_id: int, user: CurrentUser, db: DbSession) -> TicketOut:
    return to_out(get_visible_ticket(db, ticket_id, user), user)


@router.patch("/{ticket_id}", response_model=TicketOut)
def update_ticket(ticket_id: int, payload: TicketUpdate, user: StaffUser, db: DbSession) -> TicketOut:
    ticket = get_visible_ticket(db, ticket_id, user)
    changes = payload.model_dump(exclude_unset=True)
    accept = changes.pop("accept_predictions", False)

    if "assigned_agent_id" in changes and changes["assigned_agent_id"] is not None:
        agent = db.get(User, changes["assigned_agent_id"])
        if agent is None or agent.role not in (Role.agent, Role.admin) or not agent.is_active:
            raise HTTPException(status_code=422, detail="Assignee must be an active agent")

    for field in ("status", *_REVIEW_FIELDS):
        if field in changes and changes[field] is None:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")

    if accept:
        if ticket.predicted_at is None:
            raise HTTPException(status_code=409, detail="This ticket has no model recommendations to accept")
        changes.setdefault("category", ticket.predicted_category)
        changes.setdefault("priority", ticket.predicted_priority)
        changes.setdefault("sentiment", ticket.predicted_sentiment)

    if "category" in changes:
        # Free text on purpose: agents may need categories the synthetic training taxonomy lacks
        # (e.g. "Shipping" for e-commerce). The UI offers the model's 10 labels as the default list.
        changes["category"] = changes["category"].strip()
        if not changes["category"]:
            raise HTTPException(status_code=422, detail="category cannot be empty")

    if "status" in changes:
        new_status = changes["status"]
        if new_status in _CLOSED and ticket.status not in _CLOSED:
            ticket.resolved_at = datetime.now(UTC)
        elif new_status not in _CLOSED:
            ticket.resolved_at = None

    if any(f in changes for f in _REVIEW_FIELDS):
        ticket.reviewed_by_id = user.id
        ticket.reviewed_at = datetime.now(UTC)

    category_changed = "category" in changes and changes["category"] != ticket.category
    for field, value in changes.items():
        setattr(ticket, field, value)
    if category_changed:
        refresh_suggested_response(ticket)
    db.commit()
    db.refresh(ticket)
    return to_out(ticket, user)


@router.post("/{ticket_id}/repredict", response_model=TicketOut)
def repredict(ticket_id: int, user: StaffUser, db: DbSession, predictor: OptionalPredictor) -> TicketOut:
    """Re-run the current models (e.g. after a model update). Final agent-set values are untouched."""
    if predictor is None:
        raise HTTPException(status_code=503, detail="ML recommendations are unavailable: models are not loaded")
    ticket = get_visible_ticket(db, ticket_id, user)
    apply_predictions(ticket, predictor)
    if ticket.predicted_at is None:
        raise HTTPException(status_code=500, detail="Prediction failed")
    db.commit()
    db.refresh(ticket)
    return to_out(ticket, user)


@router.get("/{ticket_id}/comments", response_model=list[CommentOut])
def list_comments(ticket_id: int, user: CurrentUser, db: DbSession) -> list[TicketComment]:
    ticket = get_visible_ticket(db, ticket_id, user)
    return [c for c in ticket.comments if is_staff(user) or not c.is_internal]


@router.post("/{ticket_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(ticket_id: int, payload: CommentCreate, user: CurrentUser, db: DbSession) -> TicketComment:
    ticket = get_visible_ticket(db, ticket_id, user)
    if payload.is_internal and not is_staff(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only agents can add internal notes")
    comment = TicketComment(ticket_id=ticket.id, author_id=user.id, body=payload.body.strip(), is_internal=payload.is_internal)
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return comment

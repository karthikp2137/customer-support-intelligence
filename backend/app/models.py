import enum
from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Role(str, enum.Enum):
    customer = "customer"
    agent = "agent"
    admin = "admin"


class TicketStatus(str, enum.Enum):
    open = "open"
    in_progress = "in_progress"
    resolved = "resolved"
    closed = "closed"


class Priority(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"


class Sentiment(str, enum.Enum):
    negative = "negative"
    neutral = "neutral"
    positive = "positive"


class TicketSource(str, enum.Enum):
    web = "web"
    dataset_import = "dataset_import"
    demo = "demo"  # synthetic records created by `python -m app.seed_demo`; never real customer data


def _enum(e: type[enum.Enum]) -> Enum:
    # Stored as VARCHAR (not a native PG enum) so adding values needs no type migration.
    return Enum(e, native_enum=False, length=20, values_callable=lambda x: [m.value for m in x])


JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[Role] = mapped_column(_enum(Role), default=Role.customer)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    assigned_agent_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[TicketStatus] = mapped_column(_enum(TicketStatus), default=TicketStatus.open, index=True)
    source: Mapped[TicketSource] = mapped_column(_enum(TicketSource), default=TicketSource.web)

    # Final values: set ONLY by an agent (accepting or overriding a recommendation). NULL = not reviewed.
    category: Mapped[str | None] = mapped_column(String(60), index=True)
    priority: Mapped[Priority | None] = mapped_column(_enum(Priority), index=True)
    sentiment: Mapped[Sentiment | None] = mapped_column(_enum(Sentiment), index=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    # Model recommendations, never overwritten by agent edits
    predicted_category: Mapped[str | None] = mapped_column(String(60))
    category_confidence: Mapped[float | None] = mapped_column(Float)
    predicted_priority: Mapped[Priority | None] = mapped_column(_enum(Priority))
    priority_confidence: Mapped[float | None] = mapped_column(Float)
    predicted_sentiment: Mapped[Sentiment | None] = mapped_column(_enum(Sentiment))
    sentiment_confidence: Mapped[float | None] = mapped_column(Float)
    # Full detail per task: uncertain flag, threshold, alternatives, top_terms, source, domain note
    prediction_details: Mapped[dict | None] = mapped_column(JSONVariant)
    suggested_response: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(String(40))
    predicted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    resolution: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    customer: Mapped[User | None] = relationship(foreign_keys=[customer_id])
    assigned_agent: Mapped[User | None] = relationship(foreign_keys=[assigned_agent_id])
    reviewed_by: Mapped[User | None] = relationship(foreign_keys=[reviewed_by_id])
    comments: Mapped[list["TicketComment"]] = relationship(
        back_populates="ticket", cascade="all, delete-orphan", order_by="TicketComment.created_at"
    )


class TicketComment(Base):
    __tablename__ = "ticket_comments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    body: Mapped[str] = mapped_column(Text)
    is_internal: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    ticket: Mapped[Ticket] = relationship(back_populates="comments")
    author: Mapped[User | None] = relationship()

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import Priority, Role, Sentiment, TicketSource, TicketStatus


# ---------- Users / auth ----------
class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    full_name: str = Field(min_length=1, max_length=120)

    @field_validator("email")
    @classmethod
    def lower_email(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def bcrypt_limit(cls, v: str) -> str:
        if len(v.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 bytes")
        return v

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Full name is required")
        return v


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    created_at: datetime


class UserBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    email: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- Tickets ----------
class TicketCreate(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=5000)

    @field_validator("subject", "description")
    @classmethod
    def strip(cls, v: str) -> str:
        return v.strip()


class PredictRequest(BaseModel):
    subject: str = Field(default="", max_length=200)
    description: str = Field(min_length=1, max_length=5000)


class TicketUpdate(BaseModel):
    """Agent-only changes. Omitted fields are left untouched.

    category/priority/sentiment are the FINAL values. Setting any of them (or accept_predictions)
    records the agent as reviewer. accept_predictions copies the model's recommendations into any
    final field not explicitly given in the same request.
    """

    status: TicketStatus | None = None
    priority: Priority | None = None
    category: str | None = Field(default=None, max_length=60)
    sentiment: Sentiment | None = None
    accept_predictions: bool = False
    assigned_agent_id: int | None = None
    resolution: str | None = Field(default=None, max_length=5000)


class LabelScore(BaseModel):
    label: str
    confidence: float


class TermWeight(BaseModel):
    term: str
    weight: float


class TaskPrediction(BaseModel):
    """One model recommendation. `uncertain` = confidence below the validated threshold."""

    label: str
    confidence: float
    threshold: float
    uncertain: bool
    alternatives: list[LabelScore]
    top_terms: list[TermWeight]
    source: str
    note: str


class PredictionDetails(BaseModel):
    category: TaskPrediction
    priority: TaskPrediction
    sentiment: TaskPrediction
    source: str
    suggested_response_source: str


class PredictResponse(BaseModel):
    model_version: str
    source: str
    category: TaskPrediction
    priority: TaskPrediction
    sentiment: TaskPrediction


class MlTaskInfo(BaseModel):
    threshold: float
    held_out_macro_f1: float
    held_out_accuracy: float
    evaluated_on: str
    note: str


class MlInfo(BaseModel):
    models_loaded: bool
    # not_supplied | invalid | load_failed | loaded | unavailable; see app/ml/artifacts.py
    status: str
    detail: str
    model_version: str | None = None
    prediction_source: str | None = None
    labels: dict[str, list[str]] | None = None
    tasks: dict[str, MlTaskInfo] | None = None


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject: str
    description: str
    status: TicketStatus
    source: TicketSource
    # Final, agent-set values (None = not reviewed yet)
    category: str | None
    priority: Priority | None
    sentiment: Sentiment | None
    reviewed_at: datetime | None
    resolution: str | None
    customer: UserBrief | None
    assigned_agent: UserBrief | None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None

    # Model recommendations; only populated for agents
    prediction_status: str | None = None  # "available" | "unavailable"
    predicted_category: str | None = None
    category_confidence: float | None = None
    predicted_priority: Priority | None = None
    priority_confidence: float | None = None
    predicted_sentiment: Sentiment | None = None
    sentiment_confidence: float | None = None
    prediction_details: PredictionDetails | None = None
    suggested_response: str | None = None
    model_version: str | None = None
    predicted_at: datetime | None = None
    reviewed_by: UserBrief | None = None


class TicketList(BaseModel):
    items: list[TicketOut]
    total: int
    limit: int
    offset: int


# ---------- Analytics ----------
class FinalDistribution(BaseModel):
    counts: dict[str, int]
    not_set: int  # tickets with no agent decision for this field


class RecommendedDistribution(BaseModel):
    counts: dict[str, int]
    uncertain: int  # recommendations below the validated confidence threshold


class Agreement(BaseModel):
    compared: int  # tickets with both an agent decision and a recommendation
    kept: int
    overridden: int


class ReviewStats(BaseModel):
    reviewed: int
    not_reviewed: int
    with_predictions: int


class ResolutionStats(BaseModel):
    resolved_count: int  # tickets with a resolved_at timestamp
    avg_hours: float | None
    median_hours: float | None


class PriorityResolution(BaseModel):
    resolved_count: int
    median_hours: float | None


class DailyCount(BaseModel):
    date: str
    count: int


class AgeBucket(BaseModel):
    label: str
    min_hours: float
    max_hours: float | None  # None = open-ended
    count: int


class BacklogStats(BaseModel):
    unresolved: int  # open + in progress
    oldest_hours: float | None
    age_buckets: list[AgeBucket]


class AgreementByConfidence(BaseModel):
    confident: Agreement  # recommendation at/above the validated threshold
    uncertain: Agreement  # recommendation flagged uncertain


class CategoryOverride(BaseModel):
    recommended: str
    final: str
    count: int


class AnalyticsSummary(BaseModel):
    generated_at: datetime
    include_demo: bool  # whether synthetic demo tickets are included in every figure below
    by_source: dict[str, int]  # ALL tickets by source (ignores include_demo), so the UI can say what's synthetic
    total_tickets: int
    by_status: dict[str, int]
    review: ReviewStats
    final: dict[str, FinalDistribution]
    recommended: dict[str, RecommendedDistribution]
    agreement: dict[str, Agreement]
    agreement_by_confidence: dict[str, AgreementByConfidence]
    category_overrides: list[CategoryOverride]  # most common recommended -> final category changes
    resolution: ResolutionStats
    resolution_by_priority: dict[str, PriorityResolution]  # keyed by FINAL priority, plus "not_set"
    backlog: BacklogStats
    created_per_day: list[DailyCount]
    days: int


class CommentCreate(BaseModel):
    body: str = Field(min_length=1, max_length=5000)
    is_internal: bool = False


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    body: str
    is_internal: bool
    author: UserBrief | None
    created_at: datetime

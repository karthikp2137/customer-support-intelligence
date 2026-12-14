"""Dashboard aggregates, computed in SQL from data actually stored.

Final (agent-decided) values and model recommendations are reported separately; tickets an agent
hasn't reviewed are counted as `not_set`, never folded into a prediction.

`include_demo=false` drops synthetic demo tickets (source = "demo") from every figure; `by_source` always
reports all tickets so the UI can say how much of what it shows is synthetic.
"""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Query
from sqlalchemy import Date, cast, func, select

from app.deps import DbSession, StaffUser
from app.models import Priority, Sentiment, Ticket, TicketSource, TicketStatus
from app.schemas import AnalyticsSummary

router = APIRouter(prefix="/analytics", tags=["analytics"])

TASK_COLUMNS = (
    ("category", Ticket.category, Ticket.predicted_category),
    ("priority", Ticket.priority, Ticket.predicted_priority),
    ("sentiment", Ticket.sentiment, Ticket.predicted_sentiment),
)
# Age of unresolved tickets, in hours: [min, max)
AGE_BUCKETS = (("Under 1 day", 0, 24), ("1-3 days", 24, 72), ("3-7 days", 72, 168), ("Over 7 days", 168, None))
TOP_OVERRIDES = 8


def _value(v) -> str:
    return v.value if hasattr(v, "value") else str(v)


def _counts(db: DbSession, column, scope: list, keys: list[str] | None = None) -> tuple[dict[str, int], int]:
    """Counts per value of `column`; returns ({value: n}, n_null). Known keys are always present."""
    rows = db.execute(select(column, func.count()).where(*scope).group_by(column)).all()
    counts = {k: 0 for k in keys or []}
    not_set = 0
    for value, n in rows:
        if value is None:
            not_set = n
        else:
            counts[_value(value)] = n
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])) if keys is None else counts.items()), not_set


def _agreement(db: DbSession, final_col, pred_col, *where) -> dict[str, int]:
    both = (final_col.is_not(None), pred_col.is_not(None), *where)
    compared = db.scalar(select(func.count()).where(*both)) or 0
    kept = db.scalar(select(func.count()).where(*both, final_col == pred_col)) or 0
    return {"compared": compared, "kept": kept, "overridden": compared - kept}


def _hours(x) -> float | None:
    return round(float(x), 2) if x is not None else None


@router.get("/summary", response_model=AnalyticsSummary)
def summary(
    _: StaffUser,
    db: DbSession,
    days: int = Query(default=30, ge=1, le=365),
    include_demo: bool = True,
) -> AnalyticsSummary:
    now = datetime.now(UTC)
    scope = [] if include_demo else [Ticket.source != TicketSource.demo]

    by_source, _n = _counts(db, Ticket.source, [], [s.value for s in TicketSource])
    total = db.scalar(select(func.count()).select_from(Ticket).where(*scope)) or 0
    status, _n = _counts(db, Ticket.status, scope, [s.value for s in TicketStatus])
    priorities = [p.value for p in Priority]
    sentiments = [s.value for s in Sentiment]

    final_category, cat_unset = _counts(db, Ticket.category, scope)
    final_priority, pri_unset = _counts(db, Ticket.priority, scope, priorities)
    final_sentiment, sen_unset = _counts(db, Ticket.sentiment, scope, sentiments)

    has_pred = [Ticket.predicted_at.is_not(None), *scope]
    with_predictions = db.scalar(select(func.count()).where(*has_pred)) or 0
    rec_category, _ = _counts(db, Ticket.predicted_category, has_pred)
    rec_priority, _ = _counts(db, Ticket.predicted_priority, has_pred, priorities)
    rec_sentiment, _ = _counts(db, Ticket.predicted_sentiment, has_pred, sentiments)

    def uncertain_flag(task: str):
        return Ticket.prediction_details[task]["uncertain"].as_boolean()

    uncertain = {
        task: db.scalar(select(func.count()).where(*has_pred, uncertain_flag(task).is_(True))) or 0
        for task, _f, _p in TASK_COLUMNS
    }

    reviewed = db.scalar(select(func.count()).where(Ticket.reviewed_at.is_not(None), *scope)) or 0

    # Agreement between agent decisions and recommendations, only where both exist; split by the uncertain flag
    # so the dashboard can show whether flagged recommendations really are overridden more often.
    agreement, by_conf = {}, {}
    for task, final_col, pred_col in TASK_COLUMNS:
        agreement[task] = _agreement(db, final_col, pred_col, *scope)
        by_conf[task] = {
            "confident": _agreement(db, final_col, pred_col, *scope, uncertain_flag(task).is_(False)),
            "uncertain": _agreement(db, final_col, pred_col, *scope, uncertain_flag(task).is_(True)),
        }

    n_override = func.count().label("n")
    overrides = db.execute(
        select(Ticket.predicted_category, Ticket.category, n_override)
        .where(Ticket.category.is_not(None), Ticket.predicted_category.is_not(None),
               Ticket.category != Ticket.predicted_category, *scope)
        .group_by(Ticket.predicted_category, Ticket.category)
        .order_by(n_override.desc(), Ticket.predicted_category, Ticket.category)
        .limit(TOP_OVERRIDES)
    ).all()

    hours = func.extract("epoch", Ticket.resolved_at - Ticket.created_at) / 3600.0
    median = func.percentile_cont(0.5).within_group(hours)
    is_resolved = [Ticket.resolved_at.is_not(None), *scope]
    resolved_n, avg_h, median_h = db.execute(select(func.count(), func.avg(hours), median).where(*is_resolved)).one()
    by_priority = {k: {"resolved_count": 0, "median_hours": None} for k in (*priorities, "not_set")}
    for prio, n, med in db.execute(select(Ticket.priority, func.count(), median).where(*is_resolved)
                                   .group_by(Ticket.priority)).all():
        by_priority[_value(prio) if prio is not None else "not_set"] = {"resolved_count": n, "median_hours": _hours(med)}

    age = func.extract("epoch", now - Ticket.created_at) / 3600.0
    unresolved = [Ticket.status.in_([TicketStatus.open, TicketStatus.in_progress]), *scope]
    bucket_cols = [
        func.count().filter(age >= lo, *([age < hi] if hi is not None else [])) for _l, lo, hi in AGE_BUCKETS
    ]
    unresolved_n, oldest, *bucket_counts = db.execute(select(func.count(), func.max(age), *bucket_cols)
                                                      .where(*unresolved)).one()

    since = (now - timedelta(days=days - 1)).date()
    day = cast(Ticket.created_at, Date)
    per_day = dict(db.execute(select(day, func.count()).where(day >= since, *scope).group_by(day)).all())
    daily = [{"date": (since + timedelta(days=i)).isoformat(), "count": per_day.get(since + timedelta(days=i), 0)}
             for i in range(days)]

    return AnalyticsSummary(
        generated_at=now,
        include_demo=include_demo,
        by_source=by_source,
        total_tickets=total,
        by_status=status,
        review={"reviewed": reviewed, "not_reviewed": total - reviewed, "with_predictions": with_predictions},
        final={
            "category": {"counts": final_category, "not_set": cat_unset},
            "priority": {"counts": final_priority, "not_set": pri_unset},
            "sentiment": {"counts": final_sentiment, "not_set": sen_unset},
        },
        recommended={
            "category": {"counts": rec_category, "uncertain": uncertain["category"]},
            "priority": {"counts": rec_priority, "uncertain": uncertain["priority"]},
            "sentiment": {"counts": rec_sentiment, "uncertain": uncertain["sentiment"]},
        },
        agreement=agreement,
        agreement_by_confidence=by_conf,
        category_overrides=[{"recommended": r, "final": f, "count": n} for r, f, n in overrides],
        resolution={"resolved_count": resolved_n, "avg_hours": _hours(avg_h), "median_hours": _hours(median_h)},
        resolution_by_priority=by_priority,
        backlog={
            "unresolved": unresolved_n,
            "oldest_hours": _hours(oldest),
            "age_buckets": [
                {"label": label, "min_hours": lo, "max_hours": hi, "count": n}
                for (label, lo, hi), n in zip(AGE_BUCKETS, bucket_counts, strict=True)
            ],
        },
        created_per_day=daily,
        days=days,
    )

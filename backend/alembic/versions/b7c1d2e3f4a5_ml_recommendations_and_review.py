"""ml recommendations and agent review

- priority becomes nullable: final values are set only by agents (NULL = not yet reviewed)
- explanation -> prediction_details (holds per-task uncertainty, alternatives, top terms)
- reviewed_by_id / reviewed_at / predicted_at

Revision ID: b7c1d2e3f4a5
Revises: a21221a76859
Create Date: 2026-12-13 22:30:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b7c1d2e3f4a5"
down_revision: Union[str, None] = "a21221a76859"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_priority = sa.Enum("low", "medium", "high", name="priority", native_enum=False, length=20)


def upgrade() -> None:
    op.alter_column("tickets", "priority", existing_type=_priority, nullable=True)
    op.alter_column("tickets", "explanation", new_column_name="prediction_details")
    op.add_column("tickets", sa.Column("reviewed_by_id", sa.Integer(), nullable=True))
    op.add_column("tickets", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tickets", sa.Column("predicted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key("fk_tickets_reviewed_by_id_users", "tickets", "users", ["reviewed_by_id"], ["id"], ondelete="SET NULL")
    op.create_index(op.f("ix_tickets_reviewed_at"), "tickets", ["reviewed_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_tickets_reviewed_at"), table_name="tickets")
    op.drop_constraint("fk_tickets_reviewed_by_id_users", "tickets", type_="foreignkey")
    op.drop_column("tickets", "predicted_at")
    op.drop_column("tickets", "reviewed_at")
    op.drop_column("tickets", "reviewed_by_id")
    op.alter_column("tickets", "prediction_details", new_column_name="explanation")
    op.execute("UPDATE tickets SET priority = 'medium' WHERE priority IS NULL")
    op.alter_column("tickets", "priority", existing_type=_priority, nullable=False)

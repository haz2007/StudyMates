"""Record explicit lesson charges and payments.

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lesson_charges",
        sa.Column(
            "lesson_id",
            sa.Uuid(),
            sa.ForeignKey("lessons.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("amount_kopecks", sa.Integer(), nullable=False),
        sa.Column("due_on", sa.Date()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount_kopecks > 0", name="positive_amount"),
    )
    op.create_table(
        "lesson_payments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "lesson_id",
            sa.Uuid(),
            sa.ForeignKey("lesson_charges.lesson_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount_kopecks", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint("amount_kopecks > 0", name="positive_amount"),
    )
    op.create_index(op.f("ix_lesson_payments_lesson_id"), "lesson_payments", ["lesson_id"])


def downgrade() -> None:
    op.drop_table("lesson_payments")
    op.drop_table("lesson_charges")

"""Add optional transfer links and reports awaiting confirmation.

Revision ID: 0015
Revises: 0014
"""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tutor_profiles", sa.Column("payment_url", sa.String(2048)))
    op.create_table(
        "payment_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "lesson_id",
            sa.Uuid(),
            sa.ForeignKey("lesson_charges.lesson_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("amount_kopecks", sa.Integer(), nullable=False),
        sa.Column("approved", sa.Boolean()),
        sa.CheckConstraint("amount_kopecks > 0", name="positive_amount"),
    )
    op.create_index(
        "ix_payment_reports_pending",
        "payment_reports",
        ["lesson_id"],
        unique=True,
        postgresql_where=sa.text("approved IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("payment_reports")
    op.drop_column("tutor_profiles", "payment_url")

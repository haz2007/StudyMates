"""Text homework and review.

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "homework",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tutoring_id",
            sa.Uuid(),
            sa.ForeignKey("tutor_students.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("submission", sa.Text()),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("submitted_by_parent", sa.Boolean()),
        sa.Column("review", sa.Text()),
        sa.Column("accepted", sa.Boolean()),
    )
    op.create_index(op.f("ix_homework_tutoring_id"), "homework", ["tutoring_id"])


def downgrade() -> None:
    op.drop_table("homework")

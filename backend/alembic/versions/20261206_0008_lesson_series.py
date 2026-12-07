"""Regular lessons: a series is the same weekday and time for 2 to 26 weeks (ADR 0010).

Each week stays its own row in `lessons`, with `series_id` pointing back.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lesson_series",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tutoring_id", sa.Uuid(), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("first_date", sa.Date(), nullable=False),
        sa.Column("weeks", sa.Integer(), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("weeks BETWEEN 2 AND 26", name="weeks_range"),
        sa.ForeignKeyConstraint(["tutoring_id"], ["tutor_students.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tutor_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["student_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_lesson_series_tutoring_id"), "lesson_series", ["tutoring_id"])
    op.add_column("lessons", sa.Column("series_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        None, "lessons", "lesson_series", ["series_id"], ["id"], ondelete="SET NULL"
    )
    op.create_index(op.f("ix_lessons_series_id"), "lessons", ["series_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_lessons_series_id"), table_name="lessons")
    op.drop_constraint(op.f("fk_lessons_series_id_lesson_series"), "lessons", type_="foreignkey")
    op.drop_column("lessons", "series_id")
    op.drop_table("lesson_series")

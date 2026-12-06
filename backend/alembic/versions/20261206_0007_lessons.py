"""Lessons and booking (ADR 0010): the lessons table, no overlaps, the tutor's settings.

- `lessons`: one row per lesson, with copies of the tutor and the student of its tutoring;
- two exclusion constraints: a tutor's, and a student's, requested or confirmed lessons
  never overlap (`btree_gist` is on since 0001);
- tutor settings: confirm bookings automatically, how late a cancellation is late.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ACTIVE = "status IN ('requested', 'confirmed')"


def upgrade() -> None:
    op.add_column(
        "tutor_profiles",
        sa.Column("auto_confirm", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "tutor_profiles",
        sa.Column("late_cancel_hours", sa.Integer(), server_default="24", nullable=False),
    )
    op.create_check_constraint(
        "late_cancel_hours_range", "tutor_profiles", "late_cancel_hours BETWEEN 0 AND 168"
    )
    op.create_table(
        "lessons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tutoring_id", sa.Uuid(), nullable=False),
        sa.Column("tutor_id", sa.Uuid(), nullable=False),
        sa.Column("student_id", sa.Uuid(), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "lesson_format",
            sa.Enum(
                "online",
                "offline",
                name="lesson_format",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "requested",
                "confirmed",
                "done",
                "cancelled",
                "missed",
                name="lesson_status",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("price_kopecks", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("cancelled_by_id", sa.Uuid(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancel_reason", sa.String(length=300), nullable=True),
        sa.Column("late_cancellation", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ends_after_start"),
        sa.CheckConstraint("price_kopecks >= 0", name="price_not_negative"),
        sa.ForeignKeyConstraint(["tutoring_id"], ["tutor_students.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tutor_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["student_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["cancelled_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_lessons_tutoring_id"), "lessons", ["tutoring_id"])
    op.create_index("ix_lessons_tutor_id_starts_at", "lessons", ["tutor_id", "starts_at"])
    op.create_index("ix_lessons_student_id_starts_at", "lessons", ["student_id", "starts_at"])
    for side in ("tutor", "student"):
        op.execute(
            f"ALTER TABLE lessons ADD CONSTRAINT ex_lessons_{side}_overlap "
            f"EXCLUDE USING gist ({side}_id WITH =, tstzrange(starts_at, ends_at) WITH &&) "
            f"WHERE ({ACTIVE})"
        )


def downgrade() -> None:
    op.drop_table("lessons")
    op.drop_constraint(
        op.f("ck_tutor_profiles_late_cancel_hours_range"), "tutor_profiles", type_="check"
    )
    op.drop_column("tutor_profiles", "late_cancel_hours")
    op.drop_column("tutor_profiles", "auto_confirm")

"""Scheduling rules of a calendar: kind, hard or soft, weight, parameters in JSONB.

- a rule belongs to an account (user_id) or to a child without one (student_id);
- parameters are validated by the API; places named in them are not foreign keys.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scheduling_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "working_hours",
                "days_off",
                "buffer",
                "travel",
                "online_only",
                "daily_limit",
                "min_break",
                name="rule_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("hard", sa.Boolean(), nullable=False),
        sa.Column("weight", sa.SmallInteger(), nullable=False),
        sa.Column("params", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "num_nonnulls(user_id, student_id) = 1", name=op.f("ck_scheduling_rules_one_owner")
        ),
        sa.CheckConstraint(
            "weight BETWEEN 1 AND 10", name=op.f("ck_scheduling_rules_weight_range")
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_profiles.id"],
            name=op.f("fk_scheduling_rules_student_id_student_profiles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_scheduling_rules_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scheduling_rules")),
    )
    op.create_index(
        op.f("ix_scheduling_rules_student_id"), "scheduling_rules", ["student_id"], unique=False
    )
    op.create_index(
        op.f("ix_scheduling_rules_user_id"), "scheduling_rules", ["user_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_scheduling_rules_user_id"), table_name="scheduling_rules")
    op.drop_index(op.f("ix_scheduling_rules_student_id"), table_name="scheduling_rules")
    op.drop_table("scheduling_rules")

"""Busy time: places, schedule sources, weekly template entries, breaks, busy blocks.

- a calendar belongs to an account (user_id) or to a child without one (student_id);
- busy_blocks are expanded from a source; (source_id, occurrence_key) survives re-syncs.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "places",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("address", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("student_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "num_nonnulls(user_id, student_id) = 1", name=op.f("ck_places_one_owner")
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_profiles.id"],
            name=op.f("fk_places_student_id_student_profiles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_places_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_places")),
    )
    op.create_index(op.f("ix_places_student_id"), "places", ["student_id"], unique=False)
    op.create_index(op.f("ix_places_user_id"), "places", ["user_id"], unique=False)
    op.create_table(
        "schedule_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
                "template",
                "ics_url",
                "ics_file",
                name="source_kind",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("default_place_id", sa.Uuid(), nullable=True),
        sa.Column("term_start", sa.Date(), nullable=True),
        sa.Column("term_end", sa.Date(), nullable=True),
        sa.Column("parity_anchor", sa.Date(), nullable=True),
        sa.Column("ics_url", sa.String(length=2000), nullable=True),
        sa.Column("ics_content", sa.Text(), nullable=True),
        sa.Column("etag", sa.String(length=200), nullable=True),
        sa.Column("last_modified", sa.String(length=100), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_error", sa.String(length=64), nullable=True),
        sa.Column("last_sync_changes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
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
            "kind <> 'ics_file' OR ics_content IS NOT NULL",
            name=op.f("ck_schedule_sources_ics_file_set"),
        ),
        sa.CheckConstraint(
            "kind <> 'ics_url' OR ics_url IS NOT NULL", name=op.f("ck_schedule_sources_ics_url_set")
        ),
        sa.CheckConstraint(
            "kind <> 'template' OR (term_start IS NOT NULL AND term_end IS NOT NULL"
            " AND parity_anchor IS NOT NULL AND term_end >= term_start)",
            name=op.f("ck_schedule_sources_template_term"),
        ),
        sa.CheckConstraint(
            "num_nonnulls(user_id, student_id) = 1", name=op.f("ck_schedule_sources_one_owner")
        ),
        sa.ForeignKeyConstraint(
            ["default_place_id"],
            ["places.id"],
            name=op.f("fk_schedule_sources_default_place_id_places"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["student_id"],
            ["student_profiles.id"],
            name=op.f("fk_schedule_sources_student_id_student_profiles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_schedule_sources_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule_sources")),
    )
    op.create_index(
        op.f("ix_schedule_sources_student_id"), "schedule_sources", ["student_id"], unique=False
    )
    op.create_index(
        op.f("ix_schedule_sources_user_id"), "schedule_sources", ["user_id"], unique=False
    )
    op.create_table(
        "busy_blocks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("occurrence_key", sa.String(length=300), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=300), nullable=True),
        sa.Column("place_id", sa.Uuid(), nullable=True),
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
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_busy_blocks_ends_after_start")),
        sa.ForeignKeyConstraint(
            ["place_id"],
            ["places.id"],
            name=op.f("fk_busy_blocks_place_id_places"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["schedule_sources.id"],
            name=op.f("fk_busy_blocks_source_id_schedule_sources"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_busy_blocks")),
        sa.UniqueConstraint("source_id", "occurrence_key", name="uq_busy_blocks_source_occurrence"),
    )
    op.create_index(
        "ix_busy_blocks_source_starts_at", "busy_blocks", ["source_id", "starts_at"], unique=False
    )
    op.create_table(
        "schedule_breaks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.CheckConstraint(
            "end_date >= start_date", name=op.f("ck_schedule_breaks_end_after_start")
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["schedule_sources.id"],
            name=op.f("fk_schedule_breaks_source_id_schedule_sources"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule_breaks")),
    )
    op.create_index(
        op.f("ix_schedule_breaks_source_id"), "schedule_breaks", ["source_id"], unique=False
    )
    op.create_table(
        "schedule_template_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("starts_at", sa.Time(), nullable=False),
        sa.Column("ends_at", sa.Time(), nullable=False),
        sa.Column(
            "weeks",
            sa.Enum(
                "every",
                "odd",
                "even",
                name="week_parity",
                native_enum=False,
                create_constraint=True,
                length=32,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("place_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "ends_at > starts_at", name=op.f("ck_schedule_template_entries_ends_after_start")
        ),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6", name=op.f("ck_schedule_template_entries_weekday_range")
        ),
        sa.ForeignKeyConstraint(
            ["place_id"],
            ["places.id"],
            name=op.f("fk_schedule_template_entries_place_id_places"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["schedule_sources.id"],
            name=op.f("fk_schedule_template_entries_source_id_schedule_sources"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_schedule_template_entries")),
    )
    op.create_index(
        op.f("ix_schedule_template_entries_source_id"),
        "schedule_template_entries",
        ["source_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_schedule_template_entries_source_id"), table_name="schedule_template_entries"
    )
    op.drop_table("schedule_template_entries")
    op.drop_index(op.f("ix_schedule_breaks_source_id"), table_name="schedule_breaks")
    op.drop_table("schedule_breaks")
    op.drop_index("ix_busy_blocks_source_starts_at", table_name="busy_blocks")
    op.drop_table("busy_blocks")
    op.drop_index(op.f("ix_schedule_sources_user_id"), table_name="schedule_sources")
    op.drop_index(op.f("ix_schedule_sources_student_id"), table_name="schedule_sources")
    op.drop_table("schedule_sources")
    op.drop_index(op.f("ix_places_user_id"), table_name="places")
    op.drop_index(op.f("ix_places_student_id"), table_name="places")
    op.drop_table("places")

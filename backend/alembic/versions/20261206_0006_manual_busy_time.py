"""One-off busy time typed in by hand: a new kind of schedule source, «manual».

The calendar's hand-made blocks live in one source of this kind; syncing leaves them
alone. The kind is a varchar with a CHECK, so only the constraint changes.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = ("template", "ics_url", "ics_file")
NEW = (*OLD, "manual")


def _kinds(kinds: tuple[str, ...]) -> str:
    return "kind IN (" + ", ".join(f"'{kind}'" for kind in kinds) + ")"


def upgrade() -> None:
    op.drop_constraint(op.f("ck_schedule_sources_source_kind"), "schedule_sources", type_="check")
    op.create_check_constraint("source_kind", "schedule_sources", _kinds(NEW))


def downgrade() -> None:
    op.execute("DELETE FROM schedule_sources WHERE kind = 'manual'")
    op.drop_constraint(op.f("ck_schedule_sources_source_kind"), "schedule_sources", type_="check")
    op.create_check_constraint("source_kind", "schedule_sources", _kinds(OLD))

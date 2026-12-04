"""Online classes: a flag on weekly template entries and on busy blocks.

- a template entry is marked online by hand; its classes copy the flag;
- an imported event is online when its location is a link or says «онлайн», «Zoom»;
  existing blocks are marked here, later syncs keep the flag up to date.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-05
"""

import re
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A copy of app.domain.ics as of this revision: a migration does not follow later edits.
ONLINE_LOCATION = re.compile(
    r"https?://|\bwww\.|онлайн|online|дистанц|удал[её]нн|zoom|teams|webinar|вебинар|видеоконф",
    re.IGNORECASE,
)


def upgrade() -> None:
    for table in ("schedule_template_entries", "busy_blocks"):
        op.add_column(
            table, sa.Column("online", sa.Boolean(), server_default=sa.false(), nullable=False)
        )

    bind = op.get_bind()
    rows = bind.execute(sa.text("SELECT id, location FROM busy_blocks WHERE location IS NOT NULL"))
    online = [row.id for row in rows if ONLINE_LOCATION.search(row.location)]
    if online:
        bind.execute(
            sa.text("UPDATE busy_blocks SET online = true WHERE id = ANY(:ids)"), {"ids": online}
        )


def downgrade() -> None:
    for table in ("busy_blocks", "schedule_template_entries"):
        op.drop_column(table, "online")

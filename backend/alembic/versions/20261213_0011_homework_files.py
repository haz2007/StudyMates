"""Store bounded homework attachments.

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("homework", sa.Column("submitted_by_id", sa.Uuid()))
    op.create_foreign_key(
        None, "homework", "users", ["submitted_by_id"], ["id"], ondelete="SET NULL"
    )
    op.create_table(
        "homework_files",
        sa.Column(
            "homework_id",
            sa.Uuid(),
            sa.ForeignKey("homework.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("side", sa.String(10), primary_key=True),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("homework_files")
    op.drop_constraint(op.f("fk_homework_submitted_by_id_users"), "homework", type_="foreignkey")
    op.drop_column("homework", "submitted_by_id")

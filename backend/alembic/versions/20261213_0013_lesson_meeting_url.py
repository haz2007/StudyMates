"""Add meeting links and attach homework to a lesson.

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("lessons", sa.Column("meeting_url", sa.String(2048)))
    op.add_column("homework", sa.Column("lesson_id", sa.Uuid()))
    op.create_foreign_key(None, "homework", "lessons", ["lesson_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint(op.f("fk_homework_lesson_id_lessons"), "homework", type_="foreignkey")
    op.drop_column("homework", "lesson_id")
    op.drop_column("lessons", "meeting_url")

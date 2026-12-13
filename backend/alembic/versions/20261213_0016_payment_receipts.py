"""Allow a screenshot to accompany a payment report.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payment_reports", sa.Column("screenshot", sa.LargeBinary()))
    op.add_column("payment_reports", sa.Column("screenshot_type", sa.String(16)))


def downgrade() -> None:
    op.drop_column("payment_reports", "screenshot_type")
    op.drop_column("payment_reports", "screenshot")

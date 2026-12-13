"""Add optional SBP recipient details."""

import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tutor_profiles", sa.Column("payment_phone", sa.String(12)))
    op.add_column("tutor_profiles", sa.Column("payment_bank", sa.String(100)))


def downgrade() -> None:
    op.drop_column("tutor_profiles", "payment_bank")
    op.drop_column("tutor_profiles", "payment_phone")

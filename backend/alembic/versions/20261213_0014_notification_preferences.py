"""Add optional notification channels and Telegram account linking.

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("notification_channel", sa.String(8), server_default="off", nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_users_notification_channel"),
        "users",
        "notification_channel IN ('off', 'email', 'telegram')",
    )
    op.add_column("users", sa.Column("telegram_chat_id", sa.BigInteger()))
    op.create_unique_constraint(op.f("uq_users_telegram_chat_id"), "users", ["telegram_chat_id"])
    op.add_column("users", sa.Column("telegram_link_digest", sa.String(64)))
    op.create_unique_constraint(
        op.f("uq_users_telegram_link_digest"), "users", ["telegram_link_digest"]
    )
    op.add_column("users", sa.Column("telegram_link_expires_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("users", "telegram_link_expires_at")
    op.drop_column("users", "telegram_link_digest")
    op.drop_column("users", "telegram_chat_id")
    op.drop_column("users", "notification_channel")

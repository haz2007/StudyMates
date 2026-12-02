from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_migrations_upgrade_and_downgrade_cleanly() -> None:
    """Every migration must apply and roll back on an empty database."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))

    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_models_match_migrations() -> None:
    """Fails when a model changed without a migration (`make migration m="..."`)."""
    config = Config(str(BACKEND_DIR / "alembic.ini"))

    command.upgrade(config, "head")
    command.check(config)

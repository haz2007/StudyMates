import os

# Tests always run against a separate database; set before the app reads its settings.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://studymates:studymates@localhost:5432/studymates_test",
)

from collections.abc import AsyncIterator, Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_engine, get_sessionmaker
from app.core.mail import MemoryMailer, get_mailer
from app.main import create_app
from app.models import Base

BACKEND_DIR = Path(__file__).resolve().parents[1]

ClientFactory = Callable[[], AsyncClient]


@pytest.fixture(scope="session")
def migrated_database() -> None:
    """Bring the test database to the latest migration once per test run."""
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")


@pytest.fixture
async def db(migrated_database: None) -> None:
    """An empty database for every test that touches it."""
    tables = ", ".join(f'"{table.name}"' for table in Base.metadata.sorted_tables)
    async with get_engine().begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def session(db: None) -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


@pytest.fixture
def mailer() -> MemoryMailer:
    return MemoryMailer()


@pytest.fixture
def app(mailer: MemoryMailer) -> FastAPI:
    app = create_app()
    app.dependency_overrides[get_mailer] = lambda: mailer
    return app


@pytest.fixture
async def make_client(app: FastAPI, db: None) -> AsyncIterator[ClientFactory]:
    """Each client keeps its own cookies, i.e. is a separate logged-in person."""
    clients: list[AsyncClient] = []

    def factory() -> AsyncClient:
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        return client

    yield factory
    for client in clients:
        await client.aclose()


@pytest.fixture
def client(make_client: ClientFactory) -> AsyncClient:
    return make_client()

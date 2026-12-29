"""PostgreSQL fixtures. The schema is built by Alembic, never by create_all()."""

import os
from collections.abc import Iterator

import pytest
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from alembic import command
from app.core.config import get_settings
from tests.db_guard import unsafe_test_database_reason

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _configured_database_url() -> str | None:
    """The application's own database, from the environment or .env."""
    try:
        return get_settings().database_url
    except ValidationError:
        return None
    finally:
        get_settings.cache_clear()


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; PostgreSQL tests skipped")
    # The schema is wiped below, so refuse anything that is not clearly a test database.
    reason = unsafe_test_database_reason(
        url,
        _configured_database_url(),
        allow_remote=os.environ.get("ALLOW_REMOTE_TEST_DATABASE") == "1",
    )
    if reason:
        pytest.fail(reason)
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    yield url
    if previous is None:
        del os.environ["DATABASE_URL"]
    else:
        os.environ["DATABASE_URL"] = previous
    get_settings.cache_clear()


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    return Config(os.path.join(BACKEND_DIR, "alembic.ini"))


@pytest.fixture(scope="session")
def engine(database_url: str, alembic_config: Config) -> Iterator[Engine]:
    engine = create_engine(database_url)
    with engine.begin() as connection:
        # Ask the server too: the database actually connected to is what gets wiped.
        name = connection.scalar(text("SELECT current_database()"))
        if not name.endswith("_test"):
            pytest.fail(f"Connected to {name!r}, which is not a test database")
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    command.upgrade(alembic_config, "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    """A session whose work is rolled back after each test."""
    with engine.connect() as connection:
        transaction = connection.begin()
        with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
            yield session
        transaction.rollback()

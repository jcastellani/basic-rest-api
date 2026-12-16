"""Run the Alembic migrations against a real Postgres server.

Set TEST_POSTGRES_URL to a server where the user can create databases, for example the Compose
database: postgresql+psycopg://<user>:<password>@127.0.0.1:5432/<db>. Each test runs in its own
temporary database, which is dropped afterwards. Without the variable, these tests are skipped.
"""

import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, create_engine, inspect, make_url, text
from sqlalchemy.exc import IntegrityError

from basic_rest_api.database import Base

ADMIN_URL = os.environ.get("TEST_POSTGRES_URL")
ALEMBIC_INI = Path(__file__).parents[1] / "alembic.ini"

if ADMIN_URL is None and os.environ.get("CI"):
    # A skip would pass silently, so a misconfigured CI job must fail instead.
    pytest.fail("TEST_POSTGRES_URL must be set in CI", pytrace=False)

pytestmark = pytest.mark.skipif(ADMIN_URL is None, reason="TEST_POSTGRES_URL is not set")


@pytest.fixture
def connection() -> Iterator[Connection]:
    admin_url = make_url(ADMIN_URL)
    name = f"migration_test_{uuid.uuid4().hex[:12]}"
    # CREATE/DROP DATABASE can't run inside a transaction.
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine = create_engine(admin_url.set(database=name))
    try:
        with engine.connect() as conn:
            yield conn
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


def alembic(connection: Connection, *args: str) -> None:
    upgrade_or_downgrade, revision = args
    config = Config(ALEMBIC_INI)
    # env.py uses this connection instead of connecting with API_DATABASE_URL.
    config.attributes["connection"] = connection
    getattr(command, upgrade_or_downgrade)(config, revision)
    connection.commit()


def current_revision(connection: Connection) -> str | None:
    return MigrationContext.configure(connection).get_current_revision()


def head_revision() -> str:
    return ScriptDirectory.from_config(Config(ALEMBIC_INI)).get_current_head()


def app_tables(connection: Connection) -> set[str]:
    return set(inspect(connection).get_table_names()) - {"alembic_version"}


def test_upgrade_creates_every_table(connection: Connection) -> None:
    alembic(connection, "upgrade", "head")

    assert current_revision(connection) == head_revision()
    assert app_tables(connection) == set(Base.metadata.tables)


def test_migrated_schema_matches_models(connection: Connection) -> None:
    alembic(connection, "upgrade", "head")

    # Same comparison as `alembic check`; any difference means a migration is missing.
    context = MigrationContext.configure(connection, opts={"compare_type": True})
    assert compare_metadata(context, Base.metadata) == []


def test_downgrade_removes_everything_and_upgrade_restores_it(connection: Connection) -> None:
    alembic(connection, "upgrade", "head")

    alembic(connection, "downgrade", "base")
    assert current_revision(connection) is None
    assert app_tables(connection) == set()

    alembic(connection, "upgrade", "head")
    assert current_revision(connection) == head_revision()


def test_each_migration_downgrades_cleanly(connection: Connection) -> None:
    revisions = [s.revision for s in ScriptDirectory.from_config(Config(ALEMBIC_INI)).walk_revisions()]

    for revision in reversed(revisions):
        alembic(connection, "upgrade", revision)
        alembic(connection, "downgrade", "-1")
        alembic(connection, "upgrade", revision)

    assert current_revision(connection) == head_revision()


def test_email_uniqueness_ignores_case(connection: Connection) -> None:
    # A Postgres expression index, which the SQLite-based tests can't fully vouch for.
    alembic(connection, "upgrade", "head")
    insert = text(
        "INSERT INTO customers (given_name, family_name, email_address, created_time, last_modified_time)"
        " VALUES ('Ada', 'Lovelace', :email, now(), now())"
    )
    connection.execute(insert, {"email": "ada@example.com"})

    with pytest.raises(IntegrityError, match="uq_customers_email_address_lower"):
        connection.execute(insert, {"email": "ADA@Example.com"})

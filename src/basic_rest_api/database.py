import os
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime

from sqlalchemy import DateTime, Dialect, MetaData, TypeDecorator, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

DB_URL = os.environ["API_DATABASE_URL"]

_is_sqlite = DB_URL.startswith("sqlite")

engine = create_engine(
    os.environ.get("API_DATABASE_URL"),
    # FastAPI runs sync endpoints in a threadpool, so a connection may cross threads.
    connect_args={"check_same_thread": False} if _is_sqlite else {},
)

if _is_sqlite:

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection: sqlite3.Connection, _: object) -> None:
        dbapi_connection.execute("PRAGMA foreign_keys=ON")


SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    # Deterministic constraint names, so migrations can refer to (and later drop) them.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def utcnow() -> datetime:
    return datetime.now(UTC)


# noinspection SpellCheckingInspection
class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware UTC datetime; SQLite drops tzinfo, so reattach it on load."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.astimezone(UTC) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        # Naive values are UTC: written by this type, or by SQLite's CURRENT_TIMESTAMP.
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session

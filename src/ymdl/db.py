"""SQLite session plumbing.

The library is one file. That is the whole point: you can copy it, back it up, or delete
it without administering anything.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, event
from sqlmodel import Session, SQLModel, create_engine

DEFAULT_DB_PATH = Path("data/library.db")


def _configure_sqlite(engine: Engine) -> None:
    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_connection: object, _record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        # WAL lets the web UI read while a sync writes, instead of the reader failing
        # with "database is locked" halfway through a download run.
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()


def create_db_engine(db_path: Path = DEFAULT_DB_PATH, *, echo: bool = False) -> Engine:
    """Open (creating if needed) the library at ``db_path`` and ensure its schema."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{db_path}", echo=echo)
    _configure_sqlite(engine)
    SQLModel.metadata.create_all(engine)
    return engine


def create_memory_engine() -> Engine:
    """An in-memory library, for tests.

    ``StaticPool`` keeps every session on the same connection; without it each session
    would get a fresh, empty database.
    """
    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


@contextmanager
def session_scope(engine: Engine) -> Iterator[Session]:
    """A session that commits on success and rolls back on failure."""
    session = Session(engine)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

"""Database engine, session and schema helpers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import Settings
from .models import Base

_SQLITE_URL_PREFIXES = ("sqlite:///", "sqlite+pysqlite:///")


def sqlite_file_path(database_url: str) -> Path | None:
    """Return the filesystem path for a file-backed SQLite URL, else ``None``."""
    for prefix in _SQLITE_URL_PREFIXES:
        if database_url.startswith(prefix):
            raw_path = database_url[len(prefix) :]
            if not raw_path or raw_path.startswith(":memory:") or raw_path.startswith("file:"):
                return None
            return Path(raw_path)
    return None


def ensure_sqlite_directory(database_url: str) -> None:
    """Create the parent directory of a file-backed SQLite database if needed."""
    path = sqlite_file_path(database_url)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_engine_from_url(database_url: str) -> Engine:
    """Create a SQLAlchemy engine, enabling SQLite pragmas when applicable."""
    ensure_sqlite_directory(database_url)
    if database_url.startswith("sqlite"):
        engine = create_engine(database_url, connect_args={"check_same_thread": False})
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
        return engine
    return create_engine(database_url, pool_pre_ping=True)


def create_engine_from_settings(settings: Settings) -> Engine:
    """Create the engine for the configured database and make sure data dirs exist."""
    settings.resolved_data_dir.mkdir(parents=True, exist_ok=True)
    return create_engine_from_url(settings.resolved_database_url)


def init_db(engine: Engine) -> None:
    """Create all tables that do not exist yet."""
    Base.metadata.create_all(bind=engine)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def check_database(engine: Engine) -> None:
    """Run a trivial query to verify database connectivity; raises on failure."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

"""Shared application state holders.

The settings and session factory are created in ``main.create_app`` and stored
here so API route modules and dependencies can access them without importing
the FastAPI app instance (which would create a circular import).
"""

from __future__ import annotations

from sqlalchemy.orm import Session, sessionmaker

from .config import Settings

_settings: Settings | None = None
_session_factory: sessionmaker[Session] | None = None


def set_settings(settings: Settings) -> None:
    global _settings
    _settings = settings


def get_settings() -> Settings:
    if _settings is None:
        raise RuntimeError("Application settings have not been initialized.")
    return _settings


def set_session_factory(factory: sessionmaker[Session]) -> None:
    global _session_factory
    _session_factory = factory


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        raise RuntimeError("Database session factory has not been initialized.")
    return _session_factory

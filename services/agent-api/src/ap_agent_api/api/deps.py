"""FastAPI dependencies: authentication and database sessions."""

from __future__ import annotations

from typing import Annotated

from fastapi import Header, HTTPException
from sqlalchemy.orm import Session

from ..state import get_session_factory, get_settings


def require_service_token(
    x_service_token: Annotated[str | None, Header()] = None,
) -> None:
    """Require the service-to-service token (n8n → Agent API)."""
    settings = get_settings()
    expected = settings.service_api_token.get_secret_value()
    if not x_service_token or x_service_token != expected:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "UNAUTHORIZED",
                "message": "Missing or invalid service token. Provide it in the X-Service-Token header.",
            },
        )


def require_console_token(
    x_console_token: Annotated[str | None, Header()] = None,
) -> None:
    """Require the console token (Review Console → Agent API)."""
    settings = get_settings()
    expected = settings.console_api_token.get_secret_value()
    if not x_console_token or x_console_token != expected:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "UNAUTHORIZED",
                "message": "Missing or invalid console token. Provide it in the X-Console-Token header.",
            },
        )


def get_db_session() -> Session:
    """Return a new SQLAlchemy session for the caller to close."""
    factory = get_session_factory()
    return factory()

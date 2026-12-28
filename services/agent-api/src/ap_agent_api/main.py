"""FastAPI application factory for the AP Agent API."""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import SERVICE_NAME, __version__
from .config import Settings
from .db import check_database, create_engine_from_settings, create_session_factory, init_db
from .logging_setup import configure_logging
from .middleware import RequestContextMiddleware

APP_LOGGER_NAME = "ap_agent_api.app"
REQUEST_LOGGER_NAME = "ap_agent_api.request"
_LOCATION_PREFIXES = {"body", "query", "path", "header", "cookie"}


def _utc_timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _request_id(request: Request) -> str:
    request_id = getattr(request.state, "request_id", None)
    if isinstance(request_id, str) and request_id:
        return request_id
    return str(uuid.uuid4())


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return JSONResponse(
        status_code=status_code,
        content={"error": error, "request_id": request_id},
        headers=headers,
    )


def _field_path(location: Sequence[Any]) -> str:
    parts = [str(part) for part in location]
    if parts and parts[0] in _LOCATION_PREFIXES:
        parts = parts[1:]
    return ".".join(parts) or "body"


async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    if exc.status_code == 404:
        code = "ROUTE_NOT_FOUND"
        message = f"Route {request.method} {request.url.path} was not found."
    elif exc.status_code == 405:
        code = "METHOD_NOT_ALLOWED"
        message = f"Method {request.method} is not allowed for {request.url.path}."
    else:
        code = "HTTP_ERROR"
        message = str(exc.detail) if exc.detail else "Request failed."
    return _error_response(
        status_code=exc.status_code,
        code=code,
        message=message,
        request_id=_request_id(request),
        headers=dict(exc.headers) if exc.headers else None,
    )


async def _validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    details = [
        {
            "path": _field_path(error.get("loc", ())),
            "code": error.get("type", "invalid"),
            "message": error.get("msg", "Invalid value."),
        }
        for error in exc.errors()
    ]
    return _error_response(
        status_code=422,
        code="VALIDATION_ERROR",
        message="Request validation failed.",
        request_id=_request_id(request),
        details=details,
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a fully configured FastAPI application.

    The database schema is created on startup (idempotent) and a fresh engine
    is bound to the app instance, which keeps tests isolated and fast.
    """
    settings = settings or Settings()
    configure_logging(settings.log_level, service=SERVICE_NAME)
    logger = logging.getLogger(APP_LOGGER_NAME)

    engine = create_engine_from_settings(settings)
    init_db(engine)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "AP Agent API starting",
            extra={
                "environment": settings.app_env,
                "llm_provider": settings.llm_provider,
                "database_backend": engine.url.get_backend_name(),
            },
        )
        try:
            yield
        finally:
            engine.dispose()
            logger.info("AP Agent API stopped; database connections closed")

    app = FastAPI(
        title="AP Autopilot Agent API",
        version=__version__,
        description=(
            "Deterministic Accounts Payable controls around a tool-using AI agent. "
            "Stage 2 exposes the service foundation and health probe."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory

    app.add_middleware(RequestContextMiddleware, logger=logging.getLogger(REQUEST_LOGGER_NAME))
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)

    @app.get("/healthz", tags=["health"], summary="Liveness and database connectivity probe")
    def healthz() -> JSONResponse:
        timestamp = _utc_timestamp()
        try:
            check_database(engine)
        except Exception:
            logger.exception("Database health check failed")
            return JSONResponse(
                status_code=503,
                content={
                    "status": "degraded",
                    "service": SERVICE_NAME,
                    "version": __version__,
                    "database": "unavailable",
                    "timestamp": timestamp,
                },
            )
        return JSONResponse(
            content={
                "status": "ok",
                "service": SERVICE_NAME,
                "version": __version__,
                "environment": settings.app_env,
                "database": "ok",
                "timestamp": timestamp,
            }
        )

    return app

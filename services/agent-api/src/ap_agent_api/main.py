"""FastAPI application factory for the AP Agent API.

Wires together:

* Health probe (GET /healthz)
* Invoice intake (POST /api/v1/invoices/process) — multipart PDF + policy →
  AUTO_APPROVED / NEEDS_REVIEW / REJECTED / FAILED
* Invoice list/detail (GET /api/v1/invoices, GET /api/v1/invoices/{id})
* Human review decision (POST /api/v1/invoices/{id}/decision)
* ERP posting callback (POST /api/v1/invoices/{id}/posting-result)
* Metrics summary (GET /api/v1/metrics/summary)
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, File, Header, Request, UploadFile, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import SERVICE_NAME, __version__
from .agent import AP_Agent
from .api import decisions, invoices, metrics, posting, processing
from .api.deps import require_console_token, require_service_token
from .clients.erp import ERPClient
from .config import Settings
from .db import check_database, create_engine_from_settings, create_session_factory, init_db
from .llm import MockLLMProvider, OpenAICompatibleProvider
from .logging_setup import configure_logging
from .middleware import RequestContextMiddleware
from .models import Invoice, InvoiceStatus
from .state import set_session_factory, set_settings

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


def _field_path(location: Any) -> str:
    parts = [str(part) for part in (location or ())]
    if parts and parts[0] in _LOCATION_PREFIXES:
        parts = parts[1:]
    return ".".join(parts) or "body"


async def _http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    request_id = _request_id(request)
    if isinstance(exc.detail, dict):
        code = exc.detail.get("code", "HTTP_ERROR")
        message = exc.detail.get("message", "Request failed.")
        details = exc.detail.get("details")
    elif exc.status_code == 404:
        code = "ROUTE_NOT_FOUND"
        message = f"Route {request.method} {request.url.path} was not found."
        details = None
    elif exc.status_code == 405:
        code = "METHOD_NOT_ALLOWED"
        message = f"Method {request.method} is not allowed for {request.url.path}."
        details = None
    else:
        code = "HTTP_ERROR"
        message = str(exc.detail) if exc.detail else "Request failed."
        details = None
    return _error_response(
        status_code=exc.status_code,
        code=code,
        message=message,
        request_id=request_id,
        details=details,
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


def _build_agent(settings: Settings) -> AP_Agent:
    """Build the AP Agent with the configured LLM provider."""
    if settings.llm_provider == "mock":
        provider: MockLLMProvider | OpenAICompatibleProvider = MockLLMProvider()
    else:
        provider = OpenAICompatibleProvider(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key_value,
        )
    return AP_Agent(provider=provider, erp_client=None)  # erp_client set below


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a fully configured FastAPI application."""
    settings = settings or Settings()
    configure_logging(settings.log_level, service=SERVICE_NAME)
    logger = logging.getLogger(APP_LOGGER_NAME)

    engine = create_engine_from_settings(settings)
    init_db(engine)
    session_factory = create_session_factory(engine)

    # Shared state for dependencies and route modules
    set_settings(settings)
    set_session_factory(session_factory)

    # ERP client and AP Agent (created once per app instance, stored in state
    # so tests can replace them with mocks)
    erp_client = ERPClient(
        base_url=settings.agent_api_base_url.replace(":8000", ":4000"),
        api_key=settings.service_api_token.get_secret_value(),
    )
    agent = _build_agent(settings)
    agent.erp_client = erp_client  # type: ignore[assignment]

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
            erp_client.close()
            engine.dispose()
            logger.info("AP Agent API stopped; database connections closed")

    app = FastAPI(
        title="AP Autopilot Agent API",
        version=__version__,
        description=(
            "Deterministic Accounts Payable controls around a tool-using AI agent. "
            "Stages 2-5: service foundation, PDF extraction, deterministic policy, "
            "AI agent, intake processing, review decisions and posting callbacks."
        ),
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.erp_client = erp_client
    app.state.agent = agent

    app.add_middleware(RequestContextMiddleware, logger=logging.getLogger(REQUEST_LOGGER_NAME))
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)

    # ------------------------------------------------------------------ health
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

    # ---------------------------------------------------------------- intake
    @app.post(
        "/api/v1/invoices/process",
        tags=["invoices"],
        summary="Intake: validate, extract, run policy, persist",
    )
    async def process_invoice_endpoint(
        request: Request,
        file: UploadFile = File(..., description="Invoice PDF"),  # noqa: B008
        idempotency_key: str = Header(..., description="Idempotency key for this intake"),
        x_service_token: str | None = Header(None),
    ) -> JSONResponse:
        require_service_token(x_service_token)

        request_id = _request_id(request)

        # Read PDF bytes
        pdf_bytes = await file.read()

        session = request.app.state.session_factory()  # type: ignore[attr-defined]
        try:
            result = processing.process_invoice(
                session=session,
                filename=file.filename or "upload.pdf",
                pdf_bytes=pdf_bytes,
                idempotency_key=idempotency_key,
            agent=request.app.state.agent,  # type: ignore[attr-defined]
            erp_client=request.app.state.erp_client,  # type: ignore[attr-defined]
        )
        finally:
            session.close()

        status_code = (
            status.HTTP_200_OK
            if result["status"]
            in {
                "AUTO_APPROVED",
                "NEEDS_REVIEW",
                "REJECTED",
                "POSTED",
            }
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        if result.get("error") and result["status"] == "FAILED":
            status_code = status.HTTP_422_UNPROCESSABLE_ENTITY

        return JSONResponse(
            status_code=status_code,
            content={
                "data": jsonable_encoder(result),
                "request_id": request_id,
            },
            headers={"X-Request-Id": request_id},
        )

    # ------------------------------------------------------------------ list
    @app.get(
        "/api/v1/invoices",
        tags=["invoices"],
        summary="List invoices for the review queue",
    )
    def list_invoices_endpoint(
        request: Request,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
        x_console_token: str | None = Header(None),
    ) -> JSONResponse:
        require_console_token(x_console_token)
        request_id = _request_id(request)

        session = request.app.state.session_factory()  # type: ignore[attr-defined]
        try:
            items = invoices.list_invoices(
                session=session, status=status, limit=limit, offset=offset
            )
        finally:
            session.close()

        return JSONResponse(
            status_code=200,
            content={
                "data": items,
                "meta": {"count": len(items), "limit": limit, "offset": offset},
                "request_id": request_id,
            },
        )

    # ---------------------------------------------------------------- detail
    @app.get(
        "/api/v1/invoices/{invoice_id}",
        tags=["invoices"],
        summary="Invoice detail with audit timeline",
    )
    def get_invoice_endpoint(
        request: Request,
        invoice_id: str,
        x_console_token: str | None = Header(None),
    ) -> JSONResponse:
        require_console_token(x_console_token)
        request_id = _request_id(request)

        session = request.app.state.session_factory()  # type: ignore[attr-defined]
        try:
            detail = invoices.get_invoice(session=session, invoice_id=invoice_id)
        finally:
            session.close()

        return JSONResponse(
            status_code=200,
            content={
                "data": detail,
                "request_id": request_id,
            },
        )

    # ------------------------------------------------------------- decision
    @app.post(
        "/api/v1/invoices/{invoice_id}/decision",
        tags=["invoices"],
        summary="Human review decision (approve / reject)",
    )
    def record_decision_endpoint(
        request: Request,
        invoice_id: str,
        body: decisions.InvoiceDecisionRequest,
        x_console_token: str | None = Header(None),
    ) -> JSONResponse:
        require_console_token(x_console_token)
        request_id = _request_id(request)

        session = request.app.state.session_factory()  # type: ignore[attr-defined]
        try:
            invoice = session.get(Invoice, invoice_id)
            if not invoice:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "code": "INVOICE_NOT_FOUND",
                        "message": f"Invoice {invoice_id} was not found.",
                    },
                )
            response = decisions.record_decision(
                session=session, invoice=invoice, request=body
            )
        finally:
            session.close()

        return JSONResponse(
            status_code=200,
            content={
                "data": response.model_dump(mode="json"),
                "request_id": request_id,
            },
        )

    # ------------------------------------------------- posting-result callback
    @app.post(
        "/api/v1/invoices/{invoice_id}/posting-result",
        tags=["invoices"],
        summary="n8n callback: ERP posting result",
    )
    def posting_result_endpoint(
        request: Request,
        invoice_id: str,
        body: posting.PostingResultRequest,
        x_service_token: str | None = Header(None),
    ) -> JSONResponse:
        require_service_token(x_service_token)
        request_id = _request_id(request)

        session = request.app.state.session_factory()  # type: ignore[attr-defined]
        try:
            invoice = session.get(Invoice, invoice_id)
            if not invoice:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "code": "INVOICE_NOT_FOUND",
                        "message": f"Invoice {invoice_id} was not found.",
                    },
                )
            response = posting.record_posting_result(
                session=session, invoice=invoice, request=body
            )
        finally:
            session.close()

        return JSONResponse(
            status_code=200,
            content={
                "data": response.model_dump(),
                "request_id": request_id,
            },
        )

    # ------------------------------------------------------ posting package
    @app.get(
        "/api/v1/invoices/{invoice_id}/posting-package",
        tags=["invoices"],
        summary="ERP-ready bill package for auto-approved invoices",
    )
    def posting_package_endpoint(
        request: Request,
        invoice_id: str,
        x_service_token: str | None = Header(None),
    ) -> JSONResponse:
        require_service_token(x_service_token)
        request_id = _request_id(request)

        session = request.app.state.session_factory()  # type: ignore[attr-defined]
        try:
            invoice = session.get(Invoice, invoice_id)
            if not invoice:
                raise HTTPException(
                    status_code=404,
                    detail={
                        "code": "INVOICE_NOT_FOUND",
                        "message": f"Invoice {invoice_id} was not found.",
                    },
                )
            if invoice.status not in {
                InvoiceStatus.AUTO_APPROVED.value,
                InvoiceStatus.APPROVED_PENDING_POSTING.value,
            }:
                raise HTTPException(
                    status_code=409,
                    detail={
                        "code": "INVOICE_NOT_POSTABLE",
                        "message": (
                            f"Invoice {invoice_id} is in status {invoice.status}; "
                            "only AUTO_APPROVED or APPROVED_PENDING_POSTING "
                            "invoices have a posting package."
                        ),
                    },
                )
            package = processing._build_posting_package(invoice)
        finally:
            session.close()

        return JSONResponse(
            status_code=200,
            content={
                "data": package,
                "request_id": request_id,
            },
        )

    # -------------------------------------------------------- metrics
    @app.get(
        "/api/v1/metrics/summary",
        tags=["metrics"],
        summary="Operational metrics summary",
    )
    def metrics_summary_endpoint(
        request: Request,
        x_console_token: str | None = Header(None),
    ) -> JSONResponse:
        require_console_token(x_console_token)
        request_id = _request_id(request)

        session = request.app.state.session_factory()  # type: ignore[attr-defined]
        try:
            summary = metrics.metrics_summary(session=session)
        finally:
            session.close()

        return JSONResponse(
            status_code=200,
            content={
                "data": summary,
                "request_id": request_id,
            },
        )

    return app

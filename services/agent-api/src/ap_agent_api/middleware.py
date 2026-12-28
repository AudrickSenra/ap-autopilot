"""Request correlation and structured access logging."""

from __future__ import annotations

import logging
import re
import time
import uuid
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-Id"
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def resolve_request_id(incoming: str | None) -> str:
    """Reuse a safe incoming request ID or generate a new UUID."""
    if incoming and REQUEST_ID_PATTERN.fullmatch(incoming):
        return incoming
    return str(uuid.uuid4())


class RequestContextMiddleware:
    """Attach a request ID to every HTTP request and log one JSON line per request.

    Unhandled exceptions are converted into the standard error envelope
    without leaking internals; tracebacks go to the server log only.
    """

    def __init__(self, app: ASGIApp, *, logger: logging.Logger) -> None:
        self.app = app
        self.logger = logger

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming_request_id = Headers(scope=scope).get("x-request-id")
        request_id = resolve_request_id(incoming_request_id)
        scope.setdefault("state", {})["request_id"] = request_id

        method = scope.get("method", "GET")
        path = scope.get("path", "")
        started = time.perf_counter()
        status_code = 500
        response_started = False
        logged = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                response_started = True
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        def log_completion(*, level: int | None = None, exc_info: BaseException | None = None) -> None:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            extra: dict[str, Any] = {
                "request_id": request_id,
                "method": method,
                "path": path,
                "status": status_code,
                "duration_ms": duration_ms,
            }
            if level is None:
                if status_code < 400:
                    level = logging.INFO
                elif status_code < 500:
                    level = logging.WARNING
                else:
                    level = logging.ERROR
            message = "request completed" if status_code < 500 else "request failed"
            self.logger.log(level, message, extra=extra, exc_info=exc_info)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception as exc:
            logged = True
            status_code = 500
            log_completion(level=logging.ERROR, exc_info=exc)
            if not response_started:
                response = JSONResponse(
                    status_code=500,
                    content={
                        "error": {
                            "code": "INTERNAL_ERROR",
                            "message": "An unexpected error occurred.",
                        },
                        "request_id": request_id,
                    },
                )
                await response(scope, receive, send_with_request_id)
        finally:
            if not logged:
                log_completion()

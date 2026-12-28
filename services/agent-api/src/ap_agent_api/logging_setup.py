"""Structured JSON logging for the AP Agent API."""

from __future__ import annotations

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any, TextIO

SENSITIVE_KEY_PARTS = frozenset(
    {
        "token",
        "tokens",
        "secret",
        "secrets",
        "password",
        "passwd",
        "apikey",
        "authorization",
        "cookie",
        "cookies",
        "credential",
        "credentials",
        "key",
        "keys",
    }
)

_STANDARD_RECORD_ATTRS = frozenset(
    logging.LogRecord("ap_agent_api", logging.INFO, __file__, 0, "", (), None).__dict__
) | {"message", "asctime", "color_message"}


def is_sensitive_key(key: str) -> bool:
    """Return True when an extra field name looks like it carries a secret."""
    parts = [part for part in re.split(r"[^a-z0-9]+", key.lower()) if part]
    return any(part in SENSITIVE_KEY_PARTS for part in parts)


def _iso_timestamp(created: float) -> str:
    return (
        datetime.fromtimestamp(created, tz=UTC)
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON objects compatible with the ERP Simulator logs."""

    def __init__(self, *, service: str = "ap-agent-api") -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "level": record.levelname.lower(),
            "time": _iso_timestamp(record.created),
            "service": self.service,
            "logger": record.name,
        }
        for key, value in record.__dict__.items():
            if key in _STANDARD_RECORD_ATTRS or key.startswith("_"):
                continue
            payload[key] = "[REDACTED]" if is_sensitive_key(key) else value
        payload["msg"] = record.getMessage()
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = self.formatStack(record.stack_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def configure_logging(
    level: str,
    *,
    service: str = "ap-agent-api",
    stream: TextIO | None = None,
) -> None:
    """Install a single structured JSON handler on the root logger.

    Only handlers previously installed by this function are replaced, so
    handlers owned by test runners or embedding applications are preserved.
    """
    root = logging.getLogger()
    for existing in list(root.handlers):
        if getattr(existing, "_ap_autopilot", False):
            root.removeHandler(existing)

    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(JsonFormatter(service=service))
    handler._ap_autopilot = True
    root.addHandler(handler)
    root.setLevel(level.strip().upper())

    # The API emits its own structured access log line for every request.
    logging.getLogger("uvicorn.access").disabled = True

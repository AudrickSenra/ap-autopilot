"""Foundation API tests: health probe, error envelope, request ID.

Tests run offline using FastAPI's TestClient and a temporary SQLite database.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from ap_agent_api.config import Settings
from ap_agent_api.main import create_app
from fastapi.testclient import TestClient


@pytest.fixture
def app(tmp_path: Path) -> TestClient:
    env = tmp_path / ".env"
    env.write_text(
        "APP_ENV=testing\n"
        "LOG_LEVEL=warning\n"
        "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
        "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
        "DATABASE_URL=sqlite:///./data/ap_autopilot.db\n"
        "DATA_DIR=./data\n",
        encoding="utf-8",
    )
    settings = Settings(_env_file=env)  # type: ignore[arg-type]
    api = create_app(settings)
    return TestClient(api)


def test_healthz_returns_ok(app: TestClient) -> None:
    res = app.get("/healthz")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "ap-agent-api"
    assert body["version"] == "0.1.0"
    assert body["environment"] == "testing"
    assert body["database"] == "ok"
    assert res.headers["x-request-id"]


def test_unknown_route_returns_envelope(app: TestClient) -> None:
    res = app.get("/v1/invoices/does-not-exist")
    assert res.status_code == 404
    body = res.json()
    assert body["error"] == {
        "code": "ROUTE_NOT_FOUND",
        "message": "Route GET /v1/invoices/does-not-exist was not found.",
    }
    assert body["request_id"] == res.headers["x-request-id"]


def test_request_id_is_echoed_when_safe(app: TestClient) -> None:
    res = app.get("/healthz", headers={"X-Request-Id": "demo-request-001"})
    assert res.status_code == 200
    assert res.headers["x-request-id"] == "demo-request-001"


def test_unsafe_request_id_is_replaced(app: TestClient) -> None:
    res = app.get("/healthz", headers={"X-Request-Id": "bad <script>"})
    assert res.status_code == 200
    assert res.headers["x-request-id"] != "bad <script>"
    assert res.headers["x-request-id"].isalnum() or "-" in res.headers["x-request-id"]


def test_logs_do_not_leak_tokens() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[arg-type]
        service_api_token="dev-only-service-token-change-me",
        console_api_token="dev-only-console-token-change-me",
    )
    api = create_app(settings)
    client = TestClient(api)
    client.get("/healthz")

    captured: list[str] = []

    class Sink:
        def write(self, message: str) -> int:
            captured.append(message)
            return len(message)

        def flush(self) -> None:
            return None

    import logging

    root_logger = logging.getLogger()
    stream = logging.StreamHandler(Sink())
    root_logger.addHandler(stream)
    try:
        client.get("/healthz")
    finally:
        root_logger.removeHandler(stream)

    logs = "".join(captured)
    assert "dev-only-service-token-change-me" not in logs
    assert "dev-only-console-token-change-me" not in logs

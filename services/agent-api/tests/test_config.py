"""Configuration tests for the AP Agent API.

All tests run offline and use only test-only values that are explicitly
not production credentials.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from ap_agent_api.config import REPO_ROOT, Settings, detect_repo_root


def test_detect_repo_root_finds_repository_root() -> None:
    root = detect_repo_root()
    assert (root / ".env.example").is_file()
    assert (root / "services" / "agent-api").is_dir()
    assert root == Path(__file__).resolve().parents[3]


def test_env_file_points_at_repository_root() -> None:
    assert Settings.model_config["env_file"] == str(REPO_ROOT / ".env")


def test_valid_settings_load_from_root_env(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "APP_ENV=testing\n"
        "LOG_LEVEL=DEBUG\n"
        "AGENT_API_HOST=127.0.0.1\n"
        "AGENT_API_PORT=8099\n"
        "AGENT_API_BASE_URL=http://localhost:8099\n"
        "DATABASE_URL=sqlite:///./data/ap_autopilot.db\n"
        "DATA_DIR=./data\n"
        "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
        "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
        "LLM_PROVIDER=mock\n"
        "LLM_BASE_URL=http://localhost:11434/v1\n"
        "LLM_MODEL=qwen3.5:4b\n"
        "LLM_API_KEY=\n"
        "AUTO_APPROVE_THRESHOLD=0.85\n"
        "AUTO_APPROVE_MAX_AMOUNT_CENTS=500000\n"
        "PO_TOLERANCE_PERCENT=2\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env)  # type: ignore[arg-type]

    assert settings.app_env == "testing"
    assert settings.log_level == "debug"
    assert settings.agent_api_host == "127.0.0.1"
    assert settings.agent_api_port == 8099
    assert settings.resolved_data_dir == (REPO_ROOT / "data").resolve()
    assert settings.resolved_database_url.endswith("data/ap_autopilot.db")
    assert settings.llm_provider == "mock"
    assert settings.llm_api_key_value is None
    assert settings.auto_approve_threshold == 0.85


def test_warn_log_level_is_normalized() -> None:
    env = Path(__file__).with_name("tmp_warn.env")
    try:
        env.write_text(
            "LOG_LEVEL=warn\n"
            "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
            "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n",
            encoding="utf-8",
        )
        settings = Settings(_env_file=env)  # type: ignore[arg-type]
        assert settings.log_level == "warning"
    finally:
        env.unlink(missing_ok=True)


def test_missing_required_tokens_raise() -> None:
    env = Path(__file__).with_name("tmp_missing.env")
    try:
        env.write_text(
            "LOG_LEVEL=info\nSERVICE_API_TOKEN=dev-only-service-token-change-me\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="console_api_token"):
            Settings(_env_file=env)  # type: ignore[arg-type]
    finally:
        env.unlink(missing_ok=True)


def test_short_tokens_are_rejected() -> None:
    env = Path(__file__).with_name("tmp_short.env")
    try:
        env.write_text(
            "LOG_LEVEL=info\n"
            "SERVICE_API_TOKEN=short\n"
            "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="Token must be at least"):
            Settings(_env_file=env)  # type: ignore[arg-type]
    finally:
        env.unlink(missing_ok=True)


def test_out_of_range_threshold_and_amount_are_rejected() -> None:
    env = Path(__file__).with_name("tmp_range.env")
    try:
        env.write_text(
            "LOG_LEVEL=info\n"
            "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
            "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
            "AUTO_APPROVE_THRESHOLD=1.5\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError):
            Settings(_env_file=env)  # type: ignore[arg-type]

        env.write_text(
            "LOG_LEVEL=info\n"
            "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
            "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
            "AUTO_APPROVE_MAX_AMOUNT_CENTS=-100\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError):
            Settings(_env_file=env)  # type: ignore[arg-type]
    finally:
        env.unlink(missing_ok=True)


def test_unknown_llm_provider_is_rejected() -> None:
    env = Path(__file__).with_name("tmp_provider.env")
    try:
        env.write_text(
            "LOG_LEVEL=info\n"
            "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
            "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
            "LLM_PROVIDER=paid_cloud\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError):
            Settings(_env_file=env)  # type: ignore[arg-type]
    finally:
        env.unlink(missing_ok=True)


def test_empty_llm_api_key_is_treated_as_none() -> None:
    env = Path(__file__).with_name("tmp_llm.env")
    try:
        env.write_text(
            "LOG_LEVEL=info\n"
            "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
            "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n"
            "LLM_PROVIDER=openai_compatible\n"
            "LLM_API_KEY=\n",
            encoding="utf-8",
        )
        settings = Settings(_env_file=env)  # type: ignore[arg-type]
        assert settings.llm_provider == "openai_compatible"
        assert settings.llm_api_key_value is None
    finally:
        env.unlink(missing_ok=True)


def test_secret_token_is_masked_in_repr() -> None:
    env = Path(__file__).with_name("tmp_repr.env")
    try:
        env.write_text(
            "LOG_LEVEL=info\n"
            "SERVICE_API_TOKEN=dev-only-service-token-change-me\n"
            "CONSOLE_API_TOKEN=dev-only-console-token-change-me\n",
            encoding="utf-8",
        )
        settings = Settings(_env_file=env)  # type: ignore[arg-type]
        assert "***" in repr(settings.service_api_token)
        assert "dev-only-service-token-change-me" not in repr(settings.service_api_token)
    finally:
        env.unlink(missing_ok=True)

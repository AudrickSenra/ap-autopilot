"""Application settings for the AP Agent API.

Configuration comes from environment variables. For local development a
repository-root ``.env`` file is loaded as a fallback; real environment
variables always take precedence. Relative data paths are resolved against the
repository root so the service behaves the same regardless of the working
directory it is started from.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MIN_TOKEN_LENGTH = 16
LogLevel = Literal["debug", "info", "warning", "error", "critical"]
LlmProvider = Literal["mock", "openai_compatible"]

_LOG_LEVELS = ("debug", "info", "warning", "error", "critical")


def detect_repo_root() -> Path:
    """Locate the repository root by walking up from this file."""
    here = Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / ".env.example").is_file() and (candidate / "services" / "agent-api").is_dir():
            return candidate
    return Path.cwd()


REPO_ROOT = detect_repo_root()
ENV_FILE = REPO_ROOT / ".env"


class Settings(BaseSettings):
    """Runtime configuration for the Agent API.

    Secret values use ``SecretStr`` so they are masked in reprs and logs.
    """

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: str = "development"
    log_level: LogLevel = "info"

    agent_api_host: str = "127.0.0.1"
    agent_api_port: int = Field(default=8000, ge=1, le=65535)
    agent_api_base_url: str = "http://localhost:8000"

    database_url: str = "sqlite:///./data/ap_autopilot.db"
    data_dir: Path = Path("./data")

    service_api_token: SecretStr
    console_api_token: SecretStr

    llm_provider: LlmProvider = "mock"
    llm_base_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen3.5:4b"
    llm_api_key: SecretStr | None = None

    erp_sim_url: str = "http://erp-sim:4000"
    erp_sim_api_key: str = "dev-only-erp-api-key-change-me"

    auto_approve_threshold: float = Field(default=0.85, ge=0.0, le=1.0)
    auto_approve_max_amount_cents: int = Field(default=500_000, ge=0)
    po_tolerance_percent: float = Field(default=2.0, ge=0.0, le=100.0)

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized == "warn":
                normalized = "warning"
            if normalized not in _LOG_LEVELS:
                raise ValueError(f"LOG_LEVEL must be one of: {', '.join(_LOG_LEVELS)}.")
            return normalized
        return value

    @field_validator("app_env", "agent_api_host", "agent_api_base_url", "database_url")
    @classmethod
    def _require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be empty.")
        return cleaned

    @field_validator("service_api_token", "console_api_token")
    @classmethod
    def _check_token_strength(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().strip()) < MIN_TOKEN_LENGTH:
            raise ValueError(f"Token must be at least {MIN_TOKEN_LENGTH} characters long.")
        return value

    @field_validator("llm_api_key", mode="before")
    @classmethod
    def _empty_llm_key_is_none(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @property
    def resolved_data_dir(self) -> Path:
        """Absolute data directory; relative values are anchored at the repository root."""
        path = Path(self.data_dir).expanduser()
        return path if path.is_absolute() else (REPO_ROOT / path).resolve()

    @property
    def resolved_database_url(self) -> str:
        """Database URL with relative SQLite file paths anchored at the repository root."""
        url = self.database_url.strip()
        for prefix in ("sqlite:///", "sqlite+pysqlite:///"):
            if url.startswith(prefix):
                raw_path = url[len(prefix) :]
                if not raw_path or raw_path.startswith(":memory:") or raw_path.startswith("file:"):
                    return url
                path = Path(raw_path).expanduser()
                if not path.is_absolute():
                    path = (REPO_ROOT / path).resolve()
                return f"{prefix}{path.as_posix()}"
        return url

    @property
    def llm_api_key_value(self) -> str | None:
        """Plain LLM API key when configured, otherwise ``None``."""
        if self.llm_api_key is None:
            return None
        value = self.llm_api_key.get_secret_value().strip()
        return value or None

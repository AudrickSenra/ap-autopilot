"""Run the AP Agent API with ``python -m ap_agent_api``."""

from __future__ import annotations

import uvicorn

from .config import Settings
from .main import create_app


def main() -> None:
    settings = Settings()
    app = create_app(settings)
    uvicorn.run(
        app,
        host=settings.agent_api_host,
        port=settings.agent_api_port,
        log_config=None,
        access_log=False,
    )


if __name__ == "__main__":
    main()

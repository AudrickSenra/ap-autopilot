# Stage 6: Dockerfile for the AP Agent API (Python/FastAPI)
FROM python:3.12-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency definition first for better layer caching
COPY pyproject.toml ./

# Copy application source (needed for editable install with setuptools where=["src"])
COPY src/ ./src/

# Install Python dependencies (including dev for health checks)
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -e ".[dev]"

# Create data directory (runtime DB + uploads live here, mounted volume in Compose)
RUN mkdir -p /data

# Non-root user for security
RUN useradd -m -s /bin/bash apuser && chown -R apuser:apuser /app /data
USER apuser

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=5s --retries=5 --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')" || exit 1

CMD ["python", "-m", "ap_agent_api"]

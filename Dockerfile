# syntax=docker/dockerfile:1

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src \
    MCP_HOST=0.0.0.0

WORKDIR /app

# The base image ships an older pip with published advisories
RUN python -m pip install --no-cache-dir --upgrade "pip>=26.2"

# Create non-root user for container execution
RUN groupadd --gid 1000 appuser \
    && useradd --uid 1000 --gid 1000 --shell /bin/bash --create-home appuser

# ---------------------------------------------------------------------------
# Dev target: includes pytest, respx, ruff; mounts repo at /app in Compose
# ---------------------------------------------------------------------------
FROM base AS dev

COPY pyproject.toml ./

RUN python -c "\
import subprocess, sys, tomllib; \
data = tomllib.load(open('pyproject.toml', 'rb')); \
deps = data['project']['dependencies'] + data['project']['optional-dependencies']['dev']; \
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', *deps])"

USER appuser

CMD ["python", "-m", "fi_geo_mcp.server"]

# ---------------------------------------------------------------------------
# Runtime target: lean production image without dev/test dependencies
# ---------------------------------------------------------------------------
FROM base AS runtime

# Ownership marker for the MCP Registry (must equal "name" in server.json).
LABEL io.modelcontextprotocol.server.name="io.github.david-adegbola/fi-geo-mcp"

COPY pyproject.toml ./

RUN python -c "\
import subprocess, sys, tomllib; \
data = tomllib.load(open('pyproject.toml', 'rb')); \
deps = data['project']['dependencies']; \
subprocess.check_call([sys.executable, '-m', 'pip', 'install', '--no-cache-dir', *deps])"

COPY README.md ./
COPY src/ ./src/

RUN pip install --no-cache-dir --no-deps .

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).read()"]

ENTRYPOINT ["fi-geo-mcp"]

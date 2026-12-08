# syntax=docker/dockerfile:1

FROM python:3.12-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.11.26 /uv /uvx /bin/

WORKDIR /app

# Build dependencies for native C/C++ extensions (pyswisseph, timezonefinder)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libc6-dev \
    && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-install-project --no-dev

COPY src ./src
COPY assets ./assets
COPY alembic ./alembic
COPY alembic.ini ./
COPY scripts ./scripts
RUN uv sync --locked --no-dev


FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    TARAVYA_EPHE_DIR="/app/ephe" \
    TARAVYA_ARTIFACTS_DIR="/app/artifacts"

RUN groupadd --gid 10001 taravya \
    && useradd --uid 10001 --gid taravya --shell /usr/sbin/nologin --create-home taravya

WORKDIR /app

COPY --from=builder --chown=taravya:taravya /app/.venv /app/.venv
COPY --from=builder --chown=taravya:taravya /app/src /app/src
COPY --from=builder --chown=taravya:taravya /app/assets /app/assets
COPY --from=builder --chown=taravya:taravya /app/alembic /app/alembic
COPY --from=builder --chown=taravya:taravya /app/alembic.ini /app/alembic.ini
COPY --from=builder --chown=taravya:taravya /app/scripts /app/scripts
RUN mkdir -p /app/ephe /app/artifacts && chown -R taravya:taravya /app/ephe /app/artifacts

USER taravya

# Verify ephemeris files are mounted/present when running container commands.
CMD ["python", "scripts/fetch_ephemeris.py", "--verify-only"]

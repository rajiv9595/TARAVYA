# TARAVYA Backend (`Backend/`)

Enterprise Modular Monolith backend and precision astronomical calculation engine for **TARAVYA**.

## Milestone 1 Scope
- `src/astro_engine/core/`: Pure, stateless astronomical computation layer (Swiss Ephemeris `.se1` enforcement, historical IANA timezone resolution, Julian Day, explicit Ayanamsa/House/Node contracts, canonical snapshot versioning).
- `src/core/`: Typed runtime settings, structured JSON logging with correlation IDs, async PostgreSQL 16 connection pool (`statement_timeout`), async Redis lifecycle, and typed domain exceptions.
- `alembic/`: Async reversible migration framework.
- `scripts/fetch_ephemeris.py`: Reproducible `.se1` download and SHA-256 verification CLI.
- `tests/golden/`, `tests/unit/`, `tests/integration/`: Golden test harness, pure-engine boundary & unit suite, and PostgreSQL/Redis/Alembic integration tests.

## Quickstart
```bash
cd Backend
uv sync --locked --dev
uv run python scripts/fetch_ephemeris.py
docker compose up -d
uv run alembic upgrade head
uv run pytest
```

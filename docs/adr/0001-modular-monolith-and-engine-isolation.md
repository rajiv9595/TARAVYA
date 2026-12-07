# ADR-0001: Modular Monolith Architecture & Pure `astro_engine` Isolation

- **Status:** Accepted
- **Date:** 2026-12-07
- **Scope:** Repository layout (`Backend/`), `Backend/src/astro_engine/`, and future `Backend/src/` modules

## Context
TARAVYA is a global commercial astrology platform requiring deterministic, arc-second-accurate astronomical calculations alongside transactional PostgreSQL persistence, Redis caching, asynchronous ARQ jobs, and external integrations (payments, Meta/WhatsApp).

Prematurely splitting astronomical computation or business domains into microservices (with Kubernetes, service discovery, Kafka, or distributed sagas) introduces latency, operational complexity, and distributed consistency hazards without scale justification. Conversely, mixing SQLAlchemy ORM models, FastAPI request objects, or HTTP clients inside astronomical calculations makes the math untestable, non-deterministic, and difficult to verify against reference software such as Jagannatha Hora.

## Decision
1. **Modular Monolith in `Backend/`:**
   All backend code resides under `Backend/src/` inside a single deployable modular monolith with strict vertical boundaries:
   - `Backend/src/astro_engine/`: Pure, stateless astronomical calculation package (zero imports from `sqlalchemy`, `fastapi`, `redis`, `httpx`, `Backend/src/core/` web/DB layers, or future `models`/`repositories`/`api`/`workers` layers).
   - `Backend/src/core/`: Runtime configuration, structured JSON logging, PostgreSQL async pool, Redis lifecycle, security primitives, and infrastructure exceptions.
   - Future milestones add `models/`, `repositories/`, `services/`, `api/`, `workers/` (ARQ), and `integrations/` cleanly around these boundaries.
2. **Boundary Enforcement in CI:**
   An AST-based unit test (`Backend/tests/unit/test_engine_boundary.py`) parses every Python file under `Backend/src/astro_engine/` and fails the build if any forbidden framework, database, network, or I/O library import is introduced.
3. **Immutable Inputs & Versioned Chart Snapshots (Database Contract):**
   - Raw birth inputs (`birth_date`, `birth_time`, `lat`, `lon`, `iana_timezone`) will be stored immutably, separate from computed snapshots.
   - Computed chart outputs and Redis caches will be keyed/versioned by the canonical tuple `(profile_id, engine_version, ayanamsa, house_system, node_type)` defined in `Backend/src/astro_engine/core/versioning.py` so engine upgrades never serve stale math.
4. **No Hardcoded Astrological Settings:**
   Every calculation entry point requires explicit `Ayanamsa`, `HouseSystem`, `NodeType`, and IANA timezone / UTC inputs rather than relying on implicit module-level defaults.

## Consequences
- **Positive:** Astronomical math can be benchmarked purely in milliseconds against the Golden Test Suite (`Backend/tests/golden/`) with zero database or network setup; refactoring or upgrading `astro_engine` bumps `ENGINE_VERSION` cleanly without touching raw birth inputs.
- **Negative / Trade-offs:** Data-layer orchestration (`services/`, `repositories/`) must map domain inputs/outputs across the `astro_engine` boundary explicitly; enforced automatically by CI boundary tests.

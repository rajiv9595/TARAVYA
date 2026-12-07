# ADR-0003: Milestone 1 Engineering Assessment & Domain Trade-Offs

- **Status:** Accepted
- **Date:** 2026-12-07
- **Scope:** Milestone 1 (Foundation + Core Engine) in `Backend/`

## Context
Per Section 5–7 of the TARAVYA Engineering Protocol, all 7 backend engineering domains were evaluated prior to writing Milestone 1 code to distinguish immediate production foundations from future-scale mechanisms and unnecessary distributed complexity.

## Decision Summary

### Implemented Now (`REQUIRED` & `RECOMMENDED`)
- **Infrastructure & CI/CD:** Multi-stage non-root `Backend/Dockerfile`, `Backend/docker-compose.yml` (PostgreSQL 16 + Redis 7 with healthchecks), `uv` lockfile reproducibility, and `.github/workflows/ci.yml` enforcing `ruff`, `mypy`, AST engine-boundary checks, unit tests, golden schema tests, Alembic roundtrip checks, and integration tests.
- **Database & Migrations:** Async SQLAlchemy 2.x + `asyncpg` pool (`pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle`, `pool_pre_ping`), session-level `statement_timeout` guard on pool connect, standardized `MetaData` naming conventions, and async reversible `alembic/` configuration.
- **Reliability & Observability:** Typed domain exception hierarchies (`Backend/src/core/exceptions.py`, `Backend/src/astro_engine/core/exceptions.py`), structured JSON logging with `contextvars` correlation IDs (`Backend/src/core/logging.py`), bounded DB/Redis timeouts, and SHA-256 verified `.se1` downloads with retry/backoff.
- **Precision Astronomy & Concurrency:** Strict `.se1` guard (no Moshier fallback), `1800–2399 AD` range enforcement (`EphemerisRangeError`), historical `tzdata` + coordinate IANA resolution with explicit DST gap/fold handling, `threading.RLock` around `pyswisseph` C global state, canonical snapshot version key helper (`Backend/src/astro_engine/core/versioning.py`), and a Golden Test harness (`Backend/tests/golden/`) with zero fabricated fixtures.

### Deferred to Later Feature Milestones (`FUTURE SCALE`)
- **API & Edge Infrastructure:** Reverse proxies, load balancers, API gateways, HTTP rate limiting, and circuit breakers (deferred to API and Integrations milestones).
- **Async Processing & Real-Time:** Redis + **ARQ** workers, DLQs, scheduled transit cron jobs, SSE/WebSockets, and outbound webhooks (deferred to Workers and Real-Time milestones).
- **Data Access & Write Concurrency:** Table indexes, repository `selectinload`/`raiseload` N+1 protections, read replicas, log partitioning, optimistic/pessimistic DB locks, single-flight Redis calculation locks, and HMAC webhook signature verification (deferred to ORM/API/Integrations milestones).

### Rejected (`NOT APPLICABLE`)
- **Kubernetes & Service Discovery:** Unjustified operational overhead for a Modular Monolith at launch scale.
- **Kafka, Event-Driven Microservices, Distributed Sagas / 2PC, QStash:** Local PostgreSQL ACID transactions combined with Redis/ARQ handle background reliability without distributed transaction complexity or redundant external queues.
- **Database Sharding & Multi-Master Replication:** Cross-chart queries (e.g., matchmaking) require relational integrity on a single primary PostgreSQL instance.
- **Leader Election & Eventual Consistency for Core Data:** Birth records, chart snapshots, and payments require strong ACID consistency; `astro_engine` itself is stateless and deterministic.

## Consequences
- Milestone 1 delivers a verifiable, CI-gated foundation with zero dead code or premature distributed abstractions, while establishing the exact contracts (`ENGINE_VERSION`, `Base.metadata`, `statement_timeout`, correlation logging, `.se1` guarantees) required by Milestones 2+.

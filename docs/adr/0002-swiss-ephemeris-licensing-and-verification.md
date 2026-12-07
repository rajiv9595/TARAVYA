# ADR-0002: Swiss Ephemeris `.se1` Verification, Date Bounds, Concurrency & Licensing

- **Status:** Accepted (Legal commercial license sign-off REQUIRED prior to public commercial launch)
- **Date:** 2026-12-07
- **Scope:** `Backend/ephe/`, `Backend/scripts/fetch_ephemeris.py`, `Backend/src/astro_engine/core/ephemeris.py`

## Context
Swiss Ephemeris (`pyswisseph`) is TARAVYA's core astronomical computation dependency. Three engineering and legal risks must be explicitly controlled from Milestone 1:
1. **Silent Moshier Fallback:** By default, if `.se1` data files are missing or out of range, `libswisseph` silently falls back to the lower-precision analytical Moshier ephemeris (`SEFLG_MOSEPH`) unless explicitly detected and rejected.
2. **C-Library Global Mutable State:** `libswisseph` maintains process-global C state for the ephemeris directory (`swe_set_ephe_path`), sidereal ayanamsa mode (`swe_set_sid_mode`), and topocentric location (`swe_set_topo`). Unsynchronized concurrent execution across Python threads (e.g., `asyncio.to_thread`) will corrupt calculations.
3. **Commercial Licensing Compliance:** Swiss Ephemeris (`pyswisseph` / `libswisseph` and ephemeris data files) is dual-licensed under AGPLv3 (or GPL depending on release) and a paid commercial license from Astrodienst AG.

## Decision
1. **Verified `.se1` Files Only (`1800–2399 AD` V1 Scope):**
   - `Backend/scripts/fetch_ephemeris.py` downloads `sepl_18.se1`, `semo_18.se1`, and `seas_18.se1` from a pinned upstream `aloistr/swisseph` commit and verifies SHA-256 checksums before moving files into `Backend/ephe/`.
   - Binary `.se1` files are excluded from Git via `.gitignore` (`Backend/ephe/*.se1`) and fetched reproducibly in Docker/CI/local setups.
2. **Strict No-Fallback Runtime Assertions:**
   - Before calculations, `EphemerisEngine` verifies that all required `.se1` files exist and are readable in `ephe_dir`.
   - Before calling `swe_calc_ut`, the Julian Day (UT) is validated against the V1 supported `1800-01-01` through `2399-12-31` ephemeris bounds; out-of-range dates raise an explicit `EphemerisRangeError`.
   - Every `swe_calc_ut` call requests `SEFLG_SWIEPH` and asserts on the returned flag bitmask that `SEFLG_SWIEPH` is active and `SEFLG_MOSEPH` is absent. Any discrepancy raises `EphemerisFallbackError`.
3. **Thread-Safe C-State Serialization:**
   - All `pyswisseph` state configuration (`swe_set_ephe_path`, `swe_set_sid_mode`, `swe_set_topo`) and C calls are executed inside a single re-entrant lock (`threading.RLock`) with explicit mode re-application on every call. High-throughput horizontal CPU scaling in future milestones should use multi-process worker pools (`ProcessPoolExecutor` or separate Uvicorn/ARQ worker processes).
4. **Pre-Launch Licensing Gate (Commercial Clearance Required):**
   - Because TARAVYA is a proprietary commercial SaaS product and AGPLv3 imposes network-copyleft source disclosure obligations if distributed or hosted without a commercial license, TARAVYA **must acquire a Swiss Ephemeris Commercial License from Astrodienst AG** (or verify compliance terms for both `libswisseph` and `.se1` data files) prior to public commercial launch or production deployment.

## Consequences
- **Positive:** Zero silent accuracy degradation, deterministic thread-safe behavior under concurrent async requests, reproducible supply-chain integrity via SHA-256 digests, and unambiguous pre-launch legal visibility.
- **Action Required Before Launch:** Legal/product owners must procure and record the Astrodienst Swiss Ephemeris commercial license agreement before production go-live.

# Golden Test Reference Fixtures

This directory holds locked, verified reference chart exports (e.g., from **Jagannatha Hora**) conforming to `Backend/tests/golden/schema.py` (`schema_version: "1.0"`).

Per TARAVYA's zero-hallucination mandate, no synthetic or estimated planetary positions are pre-populated here. Once verified reference JSON fixtures (`*.json`) are added to this folder, `pytest tests/golden` automatically loads and asserts every chart within strict arc-second tolerances.

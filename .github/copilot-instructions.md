# TARAVYA Copilot Instructions

## Repository layout

- `Backend/`: FastAPI backend, Python 3.12, managed with `uv`.
- `Frontend/`: Next.js web application.
- `Mobile/`: Expo mobile application.
- `packages/shared/`: shared TypeScript contracts and helpers.

## Protected astronomy calculations

Do not alter mathematical formulas or constants inside `Backend/src/astro_engine/`
unless explicitly asked. Preserve the golden fixtures: all 119/119 checks must
remain at a maximum delta of `0.0000"` (arcseconds).

## Backend verification

Run these checks before completing backend changes:

```powershell
uv run --directory Backend ruff check .
uv run --directory Backend ruff format --check .
uv run --directory Backend mypy src tests scripts
uv run --directory Backend pytest tests/unit tests/golden -v
uv run --directory Backend python scripts/golden_fixture_cli.py compare
```

## Secrets

Never print or commit `.env` secrets, API keys, or credentials. Keep local
environment files out of Git and use environment variables or secret managers
for runtime configuration.

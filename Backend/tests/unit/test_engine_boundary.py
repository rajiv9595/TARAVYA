"""AST-based boundary test ensuring src/astro_engine/ has zero forbidden dependencies."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

ASTRO_ENGINE_DIR = Path(__file__).resolve().parents[2] / "src" / "astro_engine"

FORBIDDEN_TOP_LEVEL_MODULES = frozenset(
    {
        "aiohttp",
        "alembic",
        "asyncpg",
        "fastapi",
        "httpx",
        "pydantic",
        "pydantic_settings",
        "redis",
        "requests",
        "sqlalchemy",
        "starlette",
        "urllib3",
    }
)

FORBIDDEN_PROJECT_PREFIXES = (
    "src.api",
    "src.core",
    "src.integrations",
    "src.models",
    "src.repositories",
    "src.services",
    "src.workers",
)


def _extract_imports(py_file: Path) -> list[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level > 0:
                modules.append(f"<relative:{node.level}>.{node.module or ''}")
            elif node.module:
                modules.append(node.module)
    return modules


@pytest.mark.unit
def test_astro_engine_pure_isolation_boundary() -> None:
    """Every module in src/astro_engine/ must stay strictly free of DB/HTTP/framework imports."""
    py_files = sorted(ASTRO_ENGINE_DIR.rglob("*.py"))
    assert py_files, f"No Python files found under {ASTRO_ENGINE_DIR}"

    violations: list[str] = []
    for py_file in py_files:
        for mod in _extract_imports(py_file):
            if mod.startswith("<relative:"):
                violations.append(f"{py_file.name}: relative import {mod} disallowed")
                continue
            top_level = mod.split(".", 1)[0]
            if top_level in FORBIDDEN_TOP_LEVEL_MODULES:
                violations.append(f"{py_file.name}: forbidden external import {mod!r}")
            if any(
                mod == prefix or mod.startswith(f"{prefix}.")
                for prefix in FORBIDDEN_PROJECT_PREFIXES
            ):
                violations.append(f"{py_file.name}: forbidden layer import {mod!r}")

    assert not violations, "astro_engine isolation violations:\n" + "\n".join(violations)

"""Deterministic serialization of pure astro_engine dataclasses to JSON-safe dicts."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from enum import Enum
from typing import Any


def _serialize_key(key: Any) -> str:
    if isinstance(key, Enum):
        return str(key.value)
    return str(key)


def serialize_astro_value(value: Any) -> Any:
    """Recursively convert ``astro_engine`` outputs into strictly JSON-native primitives."""
    if value is None or isinstance(value, bool | int | str):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"Cannot serialize non-finite float to JSON: {value!r}")
        return value
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: serialize_astro_value(getattr(value, field.name)) for field in fields(value)
        }
    if isinstance(value, Mapping):
        return {_serialize_key(k): serialize_astro_value(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set | frozenset):
        return [serialize_astro_value(item) for item in value]
    raise TypeError(f"Unsupported type for astro serialization: {type(value).__name__}")


def serialize_astro_payload(obj: Any) -> dict[str, Any]:
    """Serialize an ``astro_engine`` dataclass/mapping into a top-level JSON dictionary."""
    result = serialize_astro_value(obj)
    if not isinstance(result, dict):
        raise TypeError(
            f"Expected serialized chart payload to be dict, got {type(result).__name__}"
        )
    return result

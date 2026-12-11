"""Caché en memoria con TTL.

Se usa para cotizaciones de mercado (Yahoo), que son costosas y cambian poco
durante una sesión de análisis. Nunca se usa para datos financieros: esos
viven en SQLite con su fecha de extracción.
"""

from __future__ import annotations

import time
from typing import Any, Callable

_store: dict[str, tuple[float, Any]] = {}


def get(key: str) -> Any | None:
    entry = _store.get(key)
    if entry is None:
        return None
    expires, value = entry
    if time.time() > expires:
        _store.pop(key, None)
        return None
    return value


def set(key: str, value: Any, ttl_seconds: int = 900) -> None:
    _store[key] = (time.time() + ttl_seconds, value)


def get_or_set(key: str, factory: Callable[[], Any], ttl_seconds: int = 900) -> Any:
    cached = get(key)
    if cached is not None:
        return cached
    value = factory()
    set(key, value, ttl_seconds)
    return value


def clear() -> None:
    _store.clear()

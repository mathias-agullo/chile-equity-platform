"""Contrato base de los proveedores de datos.

Un proveedor declara explícitamente si está disponible, qué credenciales
requiere y cuál es su estado. Un proveedor no disponible nunca se simula: la
plataforma informa la limitación y sigue operando con las demás fuentes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol, runtime_checkable

import pandas as pd


class ProviderError(RuntimeError):
    """Error de extracción atribuible a un proveedor concreto."""

    def __init__(self, provider: str, message: str, *, retryable: bool = True):
        super().__init__(f"[{provider}] {message}")
        self.provider = provider
        self.message = message
        self.retryable = retryable


@dataclass
class ProviderStatus:
    name: str
    label: str
    available: bool
    kind: str = "market"  # official | market | aggregator | manual
    requires_credentials: bool = False
    reason: str | None = None
    docs_url: str | None = None
    last_checked: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )


@dataclass
class RawPeriod:
    """Período tal como lo entrega el proveedor, sin normalizar."""

    end_date: str  # ISO yyyy-mm-dd
    fiscal_year: int
    fiscal_period: str  # FY | Q1..Q4
    currency: str | None
    labels: dict[str, float | None]
    raw_frames: dict[str, pd.DataFrame] = field(default_factory=dict)


@dataclass
class RawStatements:
    ticker: str
    provider: str
    source_url: str | None
    retrieved_at: str
    periods: list[RawPeriod]
    notes: list[str] = field(default_factory=list)


@dataclass
class PriceSeries:
    ticker: str
    frame: pd.DataFrame  # index=date, columnas: close, adj_close, volume
    source: str
    source_url: str | None
    retrieved_at: str
    notes: list[str] = field(default_factory=list)


@dataclass
class MacroPoint:
    code: str
    date: str
    value: float
    unit: str
    source: str
    source_url: str | None = None


@runtime_checkable
class FinancialsProvider(Protocol):
    name: str

    def status(self) -> ProviderStatus: ...

    def fetch_statements(self, ticker: str, period_type: str) -> RawStatements: ...



@runtime_checkable
class MarketProvider(Protocol):
    name: str

    def status(self) -> ProviderStatus: ...

    def fetch_prices(self, ticker: str, period: str = "10y") -> PriceSeries: ...

    def fetch_quote(self, ticker: str) -> dict[str, Any]: ...


@runtime_checkable
class MacroProvider(Protocol):
    name: str

    def status(self) -> ProviderStatus: ...

    def fetch_series(self, code: str, start: str | None = None) -> list[MacroPoint]: ...


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

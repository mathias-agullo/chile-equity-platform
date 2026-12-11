"""Panel financiero: estructura de análisis independiente de la base de datos.

Un ``FinancialPanel`` contiene los períodos ordenados y una matriz partida x
período. Todos los motores de cálculo (ratios, crecimiento, valorización)
trabajan sobre este objeto, nunca sobre SQL ni sobre la API.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

import pandas as pd

from app.domain.enums import PeriodType
from app.domain.models import Fact, PeriodMeta
from app.storage import repository as repo


@dataclass
class FinancialPanel:
    ticker: str
    period_type: PeriodType
    periods: list[PeriodMeta] = field(default_factory=list)
    frame: pd.DataFrame = field(default_factory=pd.DataFrame)
    facts: dict[tuple[int, str], Fact] = field(default_factory=dict)
    is_financial: bool = False

    # -- metadatos -----------------------------------------------------
    @property
    def currency(self) -> str | None:
        for p in reversed(self.periods):
            if p.currency:
                return p.currency
        return None

    @property
    def years(self) -> list[int]:
        return [p.fiscal_year for p in self.periods]

    def labels(self) -> list[str]:
        return [f"{p.fiscal_year} {p.fiscal_period}" for p in self.periods]

    def index_of_year(self, year: int) -> int | None:
        for i, p in enumerate(self.periods):
            if p.fiscal_year == year and p.fiscal_period == "FY":
                return i
        for i, p in enumerate(self.periods):
            if p.fiscal_year == year:
                return i
        return None

    # -- acceso a valores ----------------------------------------------
    def get(self, item: str, idx: int) -> float | None:
        if idx < 0 or idx >= len(self.periods):
            return None
        col = self.periods[idx].id
        if col is None or self.frame.empty or item not in self.frame.index:
            return None
        if col not in self.frame.columns:
            return None
        value = self.frame.at[item, col]
        if value is None or pd.isna(value):
            return None
        return float(value)

    def ebitda(self, idx: int) -> tuple[float | None, str]:
        """EBITDA único: calculado (EBIT + D&A); si falta, el reportado."""
        for key, source in (("ebitda", "derived"), ("ebitda_reported", "reported")):
            value = self.get(key, idx)
            if value is not None:
                return value, source
        return None, "missing"

    def latest(self, item: str, offset: int = 0) -> float | None:
        return self.get(item, len(self.periods) - 1 - offset)

    def prior(self, item: str, idx: int) -> float | None:
        return self.get(item, idx - 1) if idx > 0 else None

    def average(self, item: str, idx: int) -> tuple[float | None, bool]:
        """Promedio de saldo inicial y final. Devuelve (valor, usó_promedio)."""
        current = self.get(item, idx)
        previous = self.prior(item, idx)
        if current is None:
            return None, False
        if previous is None:
            return current, False
        return (current + previous) / 2.0, True

    def fact(self, idx: int, item: str) -> Fact | None:
        period = self.periods[idx]
        if period.id is None:
            return None
        return self.facts.get((period.id, item))

    def period(self, idx: int) -> PeriodMeta:
        return self.periods[idx]

    def is_empty(self) -> bool:
        return not self.periods or self.frame.empty


def load_panel(
    conn: sqlite3.Connection, ticker: str, period_type: str = "annual"
) -> FinancialPanel:
    periods = repo.list_periods(conn, ticker, period_type)
    ids = [p.id for p in periods if p.id is not None]
    frame = repo.load_facts_frame(conn, ids)
    fact_rows = repo.load_facts_detail(conn, ids)
    facts = {
        (int(r["period_id"]), str(r["item"])): Fact(
            item=r["item"], value=r["value"], unit=r["unit"],
            is_derived=bool(r["is_derived"]), formula=r["formula"],
            raw_label=r["raw_label"], source=r["source"],
        )
        for r in fact_rows
    }
    company = repo.get_company_row(conn, ticker)
    return FinancialPanel(
        ticker=ticker,
        period_type=PeriodType(period_type),
        periods=periods,
        frame=frame,
        facts=facts,
        is_financial=bool(company["is_financial"]) if company else False,
    )

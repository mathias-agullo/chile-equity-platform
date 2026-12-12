"""Valorización de bancos por retorno en exceso (Excess Return).

Con rentabilidad (ROE) y crecimiento (g) constantes:
valor = patrimonio × (ROE − g) / (Ke − g).
"""

from __future__ import annotations

import sqlite3

from pydantic import BaseModel, Field

from app.analytics.panel import load_panel
from app.valuation import service
from app.valuation.wacc import capm, default_wacc_inputs

GROWTH = 0.02  # mismo crecimiento perpetuo que usa el DCF
KE_SPREAD = 0.01  # rango mostrado: costo del patrimonio ± 1 punto
GENERAL = (
    "Cifra orientativa: depende del costo del patrimonio, armado con una beta y una prima "
    "de mercado que pueden ser genéricas."
)


class BankResult(BaseModel):
    ticker: str
    supported: bool = False
    reason: str | None = None
    currency: str | None = None
    fiscal_year: int | None = None
    book_value_per_share: float | None = None
    roe: float | None = None
    roe_by_year: dict[int, float] = Field(default_factory=dict)
    cost_of_equity: float | None = None
    risk_free: float | None = None
    beta: float | None = None
    erp: float | None = None
    growth: float | None = None
    value_per_share: float | None = None
    low: float | None = None
    high: float | None = None
    current_price: float | None = None
    upside: float | None = None
    notes: list[str] = Field(default_factory=list)


def excess_return_value(book: float, roe: float, ke: float, g: float) -> float | None:
    """``None`` si el cálculo no tiene sentido (Ke casi igual a g, o valor negativo)."""
    if ke - g < 0.01 or roe <= g:
        return None
    return book * (roe - g) / (ke - g)


def value_bank(conn: sqlite3.Connection, ticker: str) -> BankResult:
    panel = load_panel(conn, ticker, "annual")
    out = BankResult(ticker=ticker, currency=None if panel.is_empty() else panel.currency)
    if panel.is_empty() or not panel.is_financial:
        out.reason = "Este modelo es solo para bancos con estados anuales cargados."
        return out

    for i in range(1, len(panel.periods)):
        income = panel.get("net_income_parent", i)
        start, end = panel.get("equity_parent", i - 1), panel.get("equity_parent", i)
        if income is not None and start and end:
            out.roe_by_year[panel.periods[i].fiscal_year] = income / ((start + end) / 2)
    last = len(panel.periods) - 1
    equity = panel.get("equity_parent", last)
    snapshot = service.market_snapshot_for(conn, ticker)
    shares = snapshot.shares_outstanding if snapshot else None
    if not out.roe_by_year or not equity or not shares:
        out.reason = "Faltan utilidad, patrimonio o número de acciones."
        return out

    market = default_wacc_inputs(
        beta_value=snapshot.beta, beta_benchmark=snapshot.beta_benchmark,
        beta_obs=snapshot.beta_observations, beta_r2=snapshot.beta_r_squared, interest_expense=None,
        total_debt=None, market_cap=None, tax_rate_effective=None)
    if market.risk_free_rate.value is None:
        out.reason = ("Falta el supuesto de tasa libre de riesgo en CLP (app/domain/supuestos.py). "
                      "No se usa la TPM como respaldo.")
        return out
    out.fiscal_year = panel.periods[last].fiscal_year
    out.risk_free, out.beta, out.erp = market.risk_free_rate.value, market.beta.value, service.DEFAULT_ERP
    out.cost_of_equity = capm(out.risk_free, out.beta, out.erp)
    out.growth = GROWTH
    recent = list(out.roe_by_year.values())[-3:]
    out.roe = sum(recent) / len(recent)
    out.book_value_per_share = equity / shares
    book, ke = out.book_value_per_share, out.cost_of_equity
    out.value_per_share = excess_return_value(book, out.roe, ke, GROWTH)
    out.low = excess_return_value(book, out.roe, ke + KE_SPREAD, GROWTH)
    out.high = excess_return_value(book, out.roe, ke - KE_SPREAD, GROWTH)
    out.current_price = service._price_in_currency(conn, ticker, out.currency)
    if out.value_per_share is None:
        out.reason = "La rentabilidad no supera el crecimiento supuesto: no hay valor que informar."
        return out
    out.supported = True
    gap = service.date_gap_note(service._price_date(conn, ticker), panel.periods[last].end_date)
    if out.current_price and not gap:
        out.upside = out.value_per_share / out.current_price - 1
    if gap:
        out.notes.append(gap)
    if len(recent) == 3 and recent[0] > recent[1] > recent[2]:
        out.notes.append("La rentabilidad sobre el patrimonio cayó en cada uno de los últimos 3 años.")
    out.notes.append(market.beta.rationale)
    out.notes.append(GENERAL)
    return out

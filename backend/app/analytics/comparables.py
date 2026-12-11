"""Tabla comparativa sectorial.

Solo se comparan indicadores adimensionales entre industrias distintas
(márgenes, ROE, crecimiento, múltiplos). Los montos se muestran en la moneda de
reporte de cada empresa y nunca se suman entre monedas.
"""

from __future__ import annotations

import sqlite3

from pydantic import BaseModel, Field

from app.analytics.panel import load_panel
from app.analytics.ratios import compute_ratio_series
from app.domain.catalog import BY_TICKER, SHARE_STRUCTURES, peers_for
from app.storage import repository as repo
from app.valuation import service as valuation_service


class ComparableRow(BaseModel):
    ticker: str
    name: str
    industry: str
    industry_group: str
    currency: str | None = None
    is_financial: bool = False
    fiscal_year: int | None = None
    revenue: float | None = None
    revenue_growth: float | None = None
    ebitda_margin: float | None = None
    net_margin: float | None = None
    roe: float | None = None
    roa: float | None = None
    net_debt_ebitda: float | None = None
    liabilities_assets: float | None = None
    pe: float | None = None
    pb: float | None = None
    ev_ebitda: float | None = None
    ev_ebit: float | None = None
    market_cap: float | None = None
    unavailable: list[str] = Field(default_factory=list)


class ComparablesResponse(BaseModel):
    base: str
    peers: list[str]
    rows: list[ComparableRow]
    notes: list[str] = Field(default_factory=list)


def _metric(series_map: dict[str, list], key: str) -> float | None:
    series = series_map.get(key)
    if not series or not series[-1].value:
        return None
    return series[-1].value


def _row(conn: sqlite3.Connection, ticker: str) -> ComparableRow:
    seed = BY_TICKER.get(ticker)
    panel = load_panel(conn, ticker, "annual")
    name = seed.name if seed else ticker
    industry = seed.industry if seed else ""
    group = seed.industry_group if seed else ""
    if panel.is_empty():
        return ComparableRow(ticker=ticker, name=name, industry=industry,
                             industry_group=group, unavailable=["Sin estados financieros"])
    idx = len(panel.periods) - 1
    series = {s.key: s.values for s in compute_ratio_series(panel)}
    revenue = panel.get("revenue", idx)
    prior_revenue = panel.get("revenue", idx - 1)
    growth = (revenue / prior_revenue - 1) * 100 if revenue and prior_revenue else None

    multiples, inputs, _notes = valuation_service.multiples_for(conn, ticker)
    m = {x.key: x.value for x in multiples}

    row = ComparableRow(
        ticker=ticker, name=name, industry=industry, industry_group=group,
        currency=panel.currency, is_financial=panel.is_financial,
        fiscal_year=panel.periods[idx].fiscal_year, revenue=revenue,
        revenue_growth=growth,
        ebitda_margin=_metric(series, "ebitda_margin"),
        net_margin=_metric(series, "net_margin"),
        roe=_metric(series, "roe"),
        roa=_metric(series, "roa"),
        net_debt_ebitda=_metric(series, "net_debt_ebitda"),
        liabilities_assets=_metric(series, "liabilities_assets"),
        pe=m.get("pe"), pb=m.get("pb"), ev_ebitda=m.get("ev_ebitda"),
        ev_ebit=m.get("ev_ebit"),
        market_cap=inputs.get("market_cap"),
    )
    missing = []
    for label, value in (("Margen EBITDA", row.ebitda_margin), ("ROE", row.roe),
                         ("EV/EBITDA", row.ev_ebitda), ("P/E", row.pe)):
        if value is None:
            missing.append(label)
    row.unavailable = missing
    return row


def build_comparison(conn: sqlite3.Connection, ticker: str,
                     peers: list[str] | None = None) -> ComparablesResponse:
    selected = peers if peers else peers_for(ticker)
    selected = [p for p in selected if p != ticker]
    tickers = [ticker] + selected
    rows = [_row(conn, t) for t in tickers]
    notes = [
        "Los montos están en la moneda de reporte de cada empresa; no se convierten "
        "automáticamente para evitar mezclar unidades.",
        "Los indicadores porcentuales y los múltiplos sí son comparables entre monedas.",
    ]
    for t in tickers:
        if t in SHARE_STRUCTURES:
            note = valuation_service.market_snapshot_for(conn, t).market_cap_note
            if note:
                notes.append(f"{BY_TICKER[t].name}: {note}")
    if any(r.is_financial for r in rows):
        notes.append(
            "La comparación incluye instituciones financieras: EBITDA, EV/EBITDA y "
            "liquidez corriente no son aplicables y se muestran como no disponibles."
        )
    return ComparablesResponse(base=ticker, peers=selected, rows=rows, notes=notes)

"""Construcción de tablas de estados financieros para la API."""

from __future__ import annotations

import sqlite3

from app.analytics.panel import load_panel
from app.domain.enums import PeriodType
from app.domain.items import ITEMS_BY_STATEMENT
from app.domain.models import StatementColumn, StatementRowOut, StatementTable


def build_statement_table(
    conn: sqlite3.Connection, ticker: str, statement: str, period_type: str = "annual"
) -> StatementTable:
    statement = statement.upper()
    if statement not in ITEMS_BY_STATEMENT:
        raise ValueError(f"Estado no soportado: {statement}")

    panel = load_panel(conn, ticker, period_type)
    columns = [
        StatementColumn(
            period_id=p.id or 0, label=f"{p.fiscal_year} {p.fiscal_period}",
            fiscal_year=p.fiscal_year, fiscal_period=p.fiscal_period,
            end_date=p.end_date, currency=p.currency,
        )
        for p in panel.periods
    ]

    rows: list[StatementRowOut] = []
    for item in ITEMS_BY_STATEMENT[statement]:
        values = {}
        sources = {}
        derived = False
        formula = None
        for idx, period in enumerate(panel.periods):
            if period.id is None:
                continue
            values[period.id] = panel.get(item.key, idx)
            fact = panel.fact(idx, item.key)
            sources[period.id] = fact.raw_label if fact else None
            if fact and fact.is_derived:
                derived = True
                formula = fact.formula or item.derived
        rows.append(
            StatementRowOut(
                item=item.key, label=item.label, unit=item.unit, values=values,
                is_derived=derived, formula=formula, source_labels=sources,
            )
        )

    notes = []
    if panel.currency:
        notes.append(f"Cifras en {panel.currency}, en unidades (no miles).")
    if panel.periods:
        notes.append(f"Fuente: {panel.periods[-1].source}.")
        if any(p.currency and panel.currency and p.currency != panel.currency
               for p in panel.periods):
            notes.append("Advertencia: hay períodos con monedas distintas.")
    else:
        notes.append("No hay períodos cargados para este tipo de estado.")

    return StatementTable(
        ticker=ticker, statement=statement,
        period_type=PeriodType(period_type), currency=panel.currency,
        columns=columns, rows=rows, notes=notes,
    )

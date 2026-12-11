"""Reporte de calidad de datos por empresa.

La calidad se evalúa con reglas explícitas sobre los datos ya almacenados, no
con juicios de una IA. El score es un resumen, no un sustituto del detalle: la
interfaz siempre muestra las observaciones.
"""

from __future__ import annotations

import sqlite3

from app.analytics.panel import load_panel
from app.domain.enums import IssueLevel
from app.domain.models import DataQualityReport, ValidationIssue
from app.ingest.normalize import duplicate_end_dates, validate_period
from app.providers.base import utc_now
from app.storage import repository as repo


def quality_report(conn: sqlite3.Connection, ticker: str) -> DataQualityReport:
    panel = load_panel(conn, ticker, "annual")
    issues: list[ValidationIssue] = []

    if panel.is_empty():
        return DataQualityReport(
            ticker=ticker, checked_at=utc_now(), periods_checked=0,
            issues=[ValidationIssue(code="no_data", level=IssueLevel.ERROR,
                                    message="No hay estados financieros anuales cargados.",
                                    ticker=ticker)],
            score=0.0, summary={"error": 1, "warning": 0, "info": 0},
        )

    issues.extend(duplicate_end_dates(panel.periods))
    for idx, period in enumerate(panel.periods):
        facts = {s: {} for s in ("IS", "BS", "CF")}
        for item in ("revenue", "cost_of_revenue", "gross_profit", "sga", "operating_expense",
                     "ebit", "ebitda_reported", "depreciation_amortization", "pretax_income",
                     "income_tax", "net_income", "net_income_parent"):
            from app.domain.items import ITEMS_BY_KEY

            facts["IS"][item] = _fact(panel, idx, item)
        for item in ("cash_and_equivalents", "current_assets", "total_assets",
                     "current_liabilities", "total_liabilities", "equity_parent",
                     "total_equity", "total_debt", "net_debt", "inventory",
                     "accounts_receivable", "accounts_payable", "non_current_assets",
                     "short_term_debt", "long_term_debt", "minority_interest_bs",
                     "short_term_investments"):
            facts["BS"][item] = _fact(panel, idx, item)
        for item in ("operating_cash_flow", "capex", "investing_cash_flow",
                     "financing_cash_flow", "dividends_paid", "free_cash_flow"):
            facts["CF"][item] = _fact(panel, idx, item)
        issues.extend(validate_period(period, facts))

    # Consistencia de moneda entre períodos.
    currencies = {p.currency for p in panel.periods if p.currency}
    if len(currencies) > 1:
        issues.append(
            ValidationIssue(
                code="mixed_currency", level=IssueLevel.ERROR,
                message=f"Los períodos mezclan monedas: {sorted(currencies)}.",
                ticker=ticker,
            )
        )

    # Cobertura temporal.
    if len(panel.periods) < 5:
        issues.append(
            ValidationIssue(
                code="short_coverage", level=IssueLevel.WARNING,
                message=(
                    f"Solo hay {len(panel.periods)} períodos anuales. El análisis de "
                    "tendencias de 5 a 10 años queda limitado."
                ),
                ticker=ticker,
            )
        )

    # Brechas entre períodos (año faltante).
    years = sorted(p.fiscal_year for p in panel.periods)
    for a, b in zip(years, years[1:]):
        if b - a > 1:
            issues.append(
                ValidationIssue(
                    code="year_gap", level=IssueLevel.WARNING,
                    message=f"Falta el período {a + 1} entre {a} y {b}.",
                    ticker=ticker, fiscal_year=a + 1,
                )
            )

    errors = sum(1 for i in issues if i.level == IssueLevel.ERROR)
    warnings = sum(1 for i in issues if i.level == IssueLevel.WARNING)
    infos = sum(1 for i in issues if i.level == IssueLevel.INFO)

    score = 100.0
    score -= min(errors * 12.0, 60.0)
    score -= min(warnings * 4.0, 30.0)
    score -= min(infos * 1.0, 10.0)
    if len(panel.periods) >= 5:
        score = min(score + 5.0, 100.0)
    score = max(0.0, round(score, 1))

    return DataQualityReport(
        ticker=ticker, checked_at=utc_now(), periods_checked=len(panel.periods),
        issues=issues, score=score,
        summary={"error": errors, "warning": warnings, "info": infos},
    )


def _fact(panel, idx: int, item: str):
    from app.domain.models import Fact

    fact = panel.fact(idx, item)
    if fact is not None:
        return fact
    return Fact(item=item, value=panel.get(item, idx))

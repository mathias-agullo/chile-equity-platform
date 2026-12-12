"""Fixtures y datos sintéticos para pruebas.

Los tests nunca dependen de red ni de la base real: se construyen paneles con
cifras inventadas *para probar fórmulas*, no para presentarlas como datos.
"""

from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from app.domain import supuestos
from app.domain.models import Assumption  # noqa: F401  (re-export para pruebas)

from app.analytics.panel import FinancialPanel
from app.domain.enums import PeriodType
from app.domain.models import Fact, PeriodMeta


def make_panel(years=(2021, 2022, 2023, 2024, 2025), is_financial: bool = False) -> FinancialPanel:
    """Panel con una empresa industrial simple y consistente.

    Cifras en millones de la moneda de reporte.
    """
    n = len(years)
    data: dict[str, list[float]] = {
        "revenue": [1000 + 100 * i for i in range(n)],
        "cost_of_revenue": [600 + 60 * i for i in range(n)],
        "gross_profit": [400 + 40 * i for i in range(n)],
        "sga": [100 + 5 * i for i in range(n)],
        "ebit": [300 + 35 * i for i in range(n)],
        "depreciation_amortization": [50 + 2 * i for i in range(n)],
        "ebitda": [350 + 37 * i for i in range(n)],
        "ebitda_reported": [350 + 37 * i for i in range(n)],
        "interest_expense": [30 + 1 * i for i in range(n)],
        "pretax_income": [270 + 34 * i for i in range(n)],
        "income_tax": [72.9 + 9.18 * i for i in range(n)],
        "net_income": [197.1 + 24.82 * i for i in range(n)],
        "net_income_parent": [197.1 + 24.82 * i for i in range(n)],
        "total_assets": [2000 + 120 * i for i in range(n)],
        "current_assets": [800 + 40 * i for i in range(n)],
        "non_current_assets": [1200 + 80 * i for i in range(n)],
        "inventory": [200 + 10 * i for i in range(n)],
        "accounts_receivable": [150 + 8 * i for i in range(n)],
        "accounts_payable": [120 + 6 * i for i in range(n)],
        "cash_and_equivalents": [100 + 10 * i for i in range(n)],
        "current_liabilities": [500 + 20 * i for i in range(n)],
        "total_liabilities": [900 + 60 * i for i in range(n)],
        "equity_parent": [1100 + 60 * i for i in range(n)],
        "total_equity": [1100 + 60 * i for i in range(n)],
        "short_term_debt": [100 for _ in range(n)],
        "long_term_debt": [300 + 10 * i for i in range(n)],
        "total_debt": [400 + 10 * i for i in range(n)],
        "net_debt": [300 for _ in range(n)],
        "operating_cash_flow": [280 + 30 * i for i in range(n)],
        "capex": [120 + 5 * i for i in range(n)],
        "free_cash_flow": [160 + 25 * i for i in range(n)],
        "shares_diluted": [100 for _ in range(n)],
    }

    periods: list[PeriodMeta] = []
    for i, year in enumerate(years):
        periods.append(
            PeriodMeta(
                id=i + 1, ticker="TEST.SN", period_type=PeriodType.ANNUAL,
                fiscal_year=year, fiscal_period="FY", end_date=date(year, 12, 31),
                currency="CLP", source="test_fixture",
            )
        )

    frame = pd.DataFrame(
        {periods[i].id: [data[item][i] for item in data] for i in range(n)},
        index=list(data.keys()),
    )

    facts: dict[tuple[int, str], Fact] = {}
    for i, period in enumerate(periods):
        for item, values in data.items():
            facts[(period.id, item)] = Fact(item=item, value=values[i], source="test_fixture")

    return FinancialPanel(
        ticker="TEST.SN", period_type=PeriodType.ANNUAL, periods=periods,
        frame=frame, facts=facts, is_financial=is_financial,
    )


@pytest.fixture
def panel() -> FinancialPanel:
    return make_panel()


@pytest.fixture
def panel_financial() -> FinancialPanel:
    return make_panel(is_financial=True)


@pytest.fixture(autouse=True)
def test_risk_free_rates(monkeypatch):
    """Tasas libres de riesgo de PRUEBA. No son datos: el motor exige un supuesto por moneda."""
    for cur, value in (("CLP", 0.05), ("USD", 0.04)):
        monkeypatch.setitem(
            supuestos.RISK_FREE, cur,
            supuestos.ManualRate(value=value, currency=cur, tenor="prueba", as_of=date(2026, 12, 11),
                                 source="prueba (no es dato)", kind="observed",
                                 justification="VALOR DE PRUEBA, no es un dato."))

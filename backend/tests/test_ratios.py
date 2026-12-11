"""Pruebas del motor de indicadores."""

from __future__ import annotations

import pytest

from app.analytics.ratios import compute_ratio_series
from app.domain.enums import MetricStatus


def _values(panel, key):
    series = {s.key: s for s in compute_ratio_series(panel)}
    return series[key].values


def test_gross_margin(panel):
    values = _values(panel, "gross_margin")
    latest = values[-1]
    # 2025: (1400 - 840) / 1400 = 40%
    assert latest.value == pytest.approx(40.0)


def test_ebitda_margin_uses_canonical_ebitda(panel):
    values = _values(panel, "ebitda_margin")
    # 498 / 1400 = 35.5714%
    assert values[-1].value == pytest.approx(498 / 1400 * 100)


def test_roe_uses_average_equity(panel):
    values = _values(panel, "roe")
    # 2025: 296.38 / ((1280 + 1340) / 2) = 22.6244%
    assert values[-1].value == pytest.approx(296.38 / 1310 * 100)
    assert values[-1].quality == "high"


def test_first_year_roe_quality_is_medium(panel):
    values = _values(panel, "roe")
    # El primer período no tiene saldo inicial: se usa patrimonio de cierre.
    assert values[0].quality == "medium"
    assert values[0].quality_notes


def test_current_and_quick_ratio(panel):
    current = _values(panel, "current_ratio")[-1]
    quick = _values(panel, "quick_ratio")[-1]
    assert current.value == pytest.approx(960 / 580)
    assert quick.value == pytest.approx((960 - 240) / 580)


def test_net_debt_ebitda(panel):
    value = _values(panel, "net_debt_ebitda")[-1]
    assert value.value == pytest.approx(300 / 498)


def test_interest_coverage(panel):
    value = _values(panel, "interest_coverage")[-1]
    assert value.value == pytest.approx(440 / 34)


def test_dso_and_dpo(panel):
    dso = _values(panel, "dso")[-1]
    dpo = _values(panel, "dpo")[-1]
    # Cuentas por cobrar promedio 2024-2025 = (174 + 182) / 2 = 178
    assert dso.value == pytest.approx((174 + 182) / 2 / 1400 * 365)
    # Cuentas por pagar promedio 2024-2025 = (138 + 144) / 2 = 141
    assert dpo.value == pytest.approx((138 + 144) / 2 / 840 * 365)


def test_roic(panel):
    value = _values(panel, "roic")[-1]
    nopat = 440 * (1 - 109.62 / 406)
    invested = (430 + 440) / 2 + (1280 + 1340) / 2 - 140
    assert value.value == pytest.approx(nopat / invested * 100)


def test_financial_company_excludes_non_applicable_ratios(panel_financial):
    series = {s.key: s for s in compute_ratio_series(panel_financial)}
    for key in ("current_ratio", "quick_ratio", "inventory_turnover", "debt_ebitda"):
        metric = series[key].values[-1]
        assert metric.status == MetricStatus.NOT_APPLICABLE
        assert "no aplicable" in (metric.reason or "").lower()
    # ROE sí aplica a bancos
    assert series["roe"].values[-1].status == MetricStatus.OK


def test_zero_denominator_returns_undefined(panel):
    for i in range(len(panel.periods)):
        panel.frame.at["current_liabilities", panel.periods[i].id] = 0.0
    metric = _values(panel, "current_ratio")[-1]
    assert metric.value is None
    assert metric.status == MetricStatus.UNDEFINED
    assert metric.reason


def test_negative_equity_returns_undefined(panel):
    for i in range(len(panel.periods)):
        panel.frame.at["equity_parent", panel.periods[i].id] = -100.0
    metric = _values(panel, "debt_equity")[-1]
    assert metric.value is None
    assert metric.status == MetricStatus.UNDEFINED


def test_missing_data_does_not_become_zero(panel):
    for i in range(len(panel.periods)):
        panel.frame.at["inventory", panel.periods[i].id] = None
    metric = _values(panel, "quick_ratio")[-1]
    assert metric.value is None
    assert metric.status == MetricStatus.INSUFFICIENT_DATA
    assert "no se asume cero" in (metric.reason or "").lower()

"""Pruebas del DCF, valor terminal, puente EV→Equity y sensibilidad."""

from __future__ import annotations

import pytest

from app.valuation.dcf import DCFInputs, UnsupportedValuation, run_dcf
from app.valuation.sensitivity import scenarios, two_way


def base_inputs(**overrides) -> DCFInputs:
    values = dict(
        currency="CLP",
        base_year=2024,
        base_revenue=1000.0,
        projection_years=5,
        revenue_growth=[0.0],
        ebitda_margin=[0.30],
        da_pct_revenue=[0.05],
        capex_pct_revenue=[0.05],
        nwc_pct_revenue=[0.0],
        tax_rate=0.25,
        wacc=0.10,
        terminal_growth=0.0,
        net_debt=100.0,
        minority_interest=0.0,
        associates=0.0,
        shares_outstanding=100.0,
    )
    values.update(overrides)
    return DCFInputs(**values)


def test_fcff_projection_is_constant():
    result = run_dcf(base_inputs())
    # EBITDA 300, D&A 50, EBIT 250, impuestos 62.5, NOPAT 187.5
    # FCFF = 187.5 + 50 - 50 - 0 = 187.5
    for row in result.projections:
        assert row.revenue == pytest.approx(1000.0)
        assert row.ebitda == pytest.approx(300.0)
        assert row.ebit == pytest.approx(250.0)
        assert row.taxes == pytest.approx(62.5)
        assert row.nopat == pytest.approx(187.5)
        assert row.fcff == pytest.approx(187.5)


def test_present_value_and_terminal_value():
    result = run_dcf(base_inputs())
    pv_explicit = sum(187.5 / (1.1 ** t) for t in range(1, 6))
    terminal = 187.5 / 0.10
    pv_terminal = terminal / (1.1 ** 5)
    assert result.pv_explicit == pytest.approx(pv_explicit)
    assert result.terminal.value == pytest.approx(terminal)
    assert result.enterprise_value == pytest.approx(pv_explicit + pv_terminal)


def test_equity_bridge_and_per_share():
    result = run_dcf(base_inputs())
    expected_equity = result.enterprise_value - 100.0
    assert result.equity_value == pytest.approx(expected_equity)
    assert result.value_per_share == pytest.approx(expected_equity / 100.0)


def test_upside_vs_price():
    result = run_dcf(base_inputs(), current_price=10.0)
    assert result.upside == pytest.approx(result.value_per_share / 10.0 - 1.0)


def test_wacc_must_exceed_growth():
    with pytest.raises(ValueError, match="WACC"):
        run_dcf(base_inputs(wacc=0.03, terminal_growth=0.03))


def test_negative_base_revenue_unsupported():
    with pytest.raises(UnsupportedValuation):
        run_dcf(base_inputs(base_revenue=-10.0))


def test_negative_ebit_pays_no_tax():
    result = run_dcf(base_inputs(ebitda_margin=[-0.10]))
    row = result.projections[0]
    assert row.ebit < 0
    assert row.taxes == 0.0
    assert row.fcff < 0


def test_negative_equity_value_flag():
    result = run_dcf(base_inputs(net_debt=100000.0))
    assert result.equity_value < 0
    assert result.value_per_share is None and result.upside is None
    assert not any(c.code == "missing_shares" for c in result.checks)
    assert any(c.code == "negative_equity_value" for c in result.checks)


def test_missing_shares_flagged():
    result = run_dcf(base_inputs(shares_outstanding=None))
    assert result.value_per_share is None
    assert any(c.code == "missing_shares" for c in result.checks)


def test_exit_multiple_terminal_value():
    result = run_dcf(base_inputs(terminal_method="exit_multiple", exit_ev_ebitda=8.0))
    # EBITDA 300 * 8 = 2400
    assert result.terminal.value == pytest.approx(2400.0)


def test_nwc_investment_reduces_fcff():
    result = run_dcf(base_inputs(nwc_pct_revenue=[0.10], revenue_growth=[0.10]))
    row = result.projections[0]
    assert row.delta_nwc > 0
    # FCFF = NOPAT + D&A - CAPEX - ΔCT
    assert row.fcff == pytest.approx(row.nopat + row.depreciation_amortization - row.capex - row.delta_nwc)


def test_sensitivity_axes_and_base_cell():
    inputs = base_inputs()
    matrix = two_way(inputs, "wacc", "terminal_growth",
                     [0.08, 0.10, 0.12], [0.0, 0.01, 0.02])
    assert len(matrix.values) == 3
    assert all(len(row) == 3 for row in matrix.values)
    # A mayor WACC, menor valor
    top = matrix.values[0][0]
    bottom = matrix.values[2][0]
    assert top > bottom
    assert matrix.base_cell == (1, 0)


def test_sensitivity_handles_invalid_cells():
    matrix = two_way(base_inputs(wacc=0.10, terminal_growth=0.02), "wacc", "terminal_growth",
                     [0.03], [0.05])
    # WACC 3% con g 5% es inválido: la celda no rompe, devuelve None.
    assert matrix.values[0][0] is None


def test_scenarios_order():
    result = scenarios(base_inputs(), current_price=10.0)
    names = [s.name for s in result.scenarios]
    assert names == ["Pesimista", "Base", "Optimista"]
    values = [s.value_per_share for s in result.scenarios]
    assert values[0] < values[1] < values[2]


def test_projection_extends_scalar_assumptions():
    result = run_dcf(base_inputs(revenue_growth=[0.05]))
    assert len(result.projections) == 5
    assert result.projections[-1].revenue == pytest.approx(1000 * 1.05 ** 5)

"""Pruebas de CAPM y WACC."""

from __future__ import annotations

import pytest

from app.domain.models import Assumption
from app.valuation.wacc import (
    WACCInputs,
    after_tax_cost_of_debt,
    capm,
    compute_wacc,
)


def _inputs(**overrides) -> WACCInputs:
    values = {
        "risk_free_rate": 0.04,
        "equity_risk_premium": 0.06,
        "beta": 1.2,
        "cost_of_debt": 0.07,
        "tax_rate": 0.27,
        "equity_weight": 0.6,
        "debt_weight": 0.4,
    }
    values.update(overrides)
    return WACCInputs(
        risk_free_rate=Assumption(value=values["risk_free_rate"], unit="%"),
        equity_risk_premium=Assumption(value=values["equity_risk_premium"], unit="%"),
        beta=Assumption(value=values["beta"], unit="x"),
        cost_of_debt=Assumption(value=values["cost_of_debt"], unit="%"),
        tax_rate=Assumption(value=values["tax_rate"], unit="%"),
        equity_weight=Assumption(value=values["equity_weight"], unit="%"),
        debt_weight=Assumption(value=values["debt_weight"], unit="%"),
    )


def test_capm():
    # 4% + 1.2 * 6% = 11.2%
    assert capm(0.04, 1.2, 0.06) == pytest.approx(0.112)


def test_capm_with_country_risk():
    assert capm(0.04, 1.2, 0.06, 0.015) == pytest.approx(0.127)


def test_capm_missing_input():
    assert capm(None, 1.2, 0.06) is None


def test_after_tax_cost_of_debt():
    # 7% * (1 - 27%) = 5.11%
    assert after_tax_cost_of_debt(0.07, 0.27) == pytest.approx(0.0511)


def test_wacc():
    result = compute_wacc(_inputs())
    # 0.6 * 0.112 + 0.4 * 0.0511 = 0.08764
    assert result.wacc == pytest.approx(0.08764)
    assert result.cost_of_equity == pytest.approx(0.112)
    assert not result.warnings


def test_wacc_normalizes_weights():
    result = compute_wacc(_inputs(equity_weight=0.8, debt_weight=0.4))
    assert any("normalizan" in w for w in result.warnings)
    weights = result.components
    assert weights["equity_weight"] == pytest.approx(0.8 / 1.2)
    assert weights["debt_weight"] == pytest.approx(0.4 / 1.2)


def test_wacc_missing_components():
    result = compute_wacc(_inputs(beta=None))
    assert result.wacc is None
    assert any("beta" in w.lower() for w in result.warnings)


@pytest.mark.parametrize("interest,expected", [(20.0, 0.05), (80.0, 0.08)])
def test_cost_of_debt_never_below_risk_free(interest, expected):
    from app.valuation.wacc import default_wacc_inputs

    inputs = default_wacc_inputs(
        beta_value=None, beta_obs=None, beta_r2=None, interest_expense=interest,
        total_debt=1000.0, market_cap=1000.0, tax_rate_effective=0.27,
        tpm_percent=5.0, tpm_date="2026-01-01")
    assert inputs.cost_of_debt.value == pytest.approx(expected)

"""Fase 3: moneda, nominalidad, tasa libre de riesgo sin TPM y validaciones del motor."""

from __future__ import annotations

import inspect
from datetime import date
from types import SimpleNamespace

import pandas as pd
import pytest

from app.domain import supuestos
from app.domain.models import Assumption, MarketSnapshot
from app.valuation import service
from app.valuation.checks import InputError, check_currency, check_rate, date_gap_note
from app.valuation.service import ValuationUnsupported
from app.valuation.wacc import default_wacc_inputs

ANDINA = "ANDINA-B.SN"


def _run_market(monkeypatch, currency: str, fx: float = 1.0):
    snapshot = MarketSnapshot(ticker=ANDINA, market_cap=1e12, shares_outstanding=946_570_604)
    monkeypatch.setattr(service.repo, "load_prices", lambda c, t: pd.DataFrame({"close": [1.0]}))
    monkeypatch.setattr(service, "market_snapshot_for", lambda c, t: snapshot)
    monkeypatch.setattr(service, "_fx_to_currency", lambda c, cur: fx)
    panel = SimpleNamespace(currency=currency,
                            get=lambda item, i: 1e11 if item == "total_debt" else None)
    return service._market_and_wacc(None, ANDINA, panel, 0,
                                    SimpleNamespace(end_date=date(2025, 12, 31)),
                                    0.27, "computed", [])


# 1-2. Valorización en CLP y en USD: la tasa libre de riesgo sale de la moneda de los flujos.
def test_clp_flows_use_clp_risk_free(monkeypatch):
    inputs = _run_market(monkeypatch, "CLP")[0]
    assert inputs.risk_free_rate.currency == "CLP"
    assert inputs.risk_free_rate.value == pytest.approx(0.05)


def test_usd_flows_use_usd_risk_free(monkeypatch):
    inputs = _run_market(monkeypatch, "USD", fx=900.0)[0]
    assert inputs.risk_free_rate.currency == "USD"
    assert inputs.risk_free_rate.value == pytest.approx(0.04)


# 3-4. Combinaciones incompatibles y crecimiento terminal de otra moneda.
def test_currency_mismatch_is_rejected():
    with pytest.raises(InputError, match="Moneda incompatible"):
        check_currency("USD", {"tasa libre de riesgo": "CLP"})


def test_terminal_growth_follows_flow_currency():
    assert supuestos.terminal_growth("USD").currency == "USD"
    with pytest.raises(ValuationUnsupported, match="crecimiento perpetuo en EUR"):
        service._terminal_growth(0.08, [], "EUR")


# 5. Beta estimado frente a beta asumido.
def test_low_quality_beta_is_labelled_as_assumption():
    inputs = default_wacc_inputs(beta_value=0.8, beta_obs=500, beta_r2=0.01,
                                 interest_expense=None, total_debt=None, market_cap=None,
                                 tax_rate_effective=None)
    assert inputs.beta.value == 1.0 and inputs.beta.kind == "assumption_default"
    assert "SUPUESTO" in inputs.beta.rationale


# 6. Falta la tasa libre de riesgo: se bloquea, no se usa la TPM.
def test_missing_risk_free_blocks_valuation(monkeypatch):
    monkeypatch.setitem(supuestos.RISK_FREE, "CLP",
                        supuestos.ManualRate(None, "CLP", "x", None, None, "pendiente"))
    with pytest.raises(ValuationUnsupported, match="Falta la tasa libre de riesgo"):
        _run_market(monkeypatch, "CLP")


def test_tpm_is_not_an_input_anymore():
    assert "tpm_percent" not in inspect.signature(default_wacc_inputs).parameters


# 7. Costo de deuda con información incompleta: sin gasto financiero no hay Kd, y queda marcado.
def test_cost_of_debt_without_interest_is_flagged():
    inputs = default_wacc_inputs(beta_value=None, beta_obs=None, beta_r2=None,
                                 interest_expense=None, total_debt=1000.0, market_cap=1000.0,
                                 tax_rate_effective=0.27)
    assert inputs.cost_of_debt.kind == "assumption_default"
    assert inputs.cost_of_debt.source and "supuesto" in inputs.cost_of_debt.source


def test_interest_line_is_marked_as_approximation():
    inputs = default_wacc_inputs(beta_value=None, beta_obs=None, beta_r2=None,
                                 interest_expense=60.0, total_debt=1000.0, market_cap=1000.0,
                                 tax_rate_effective=0.27)
    assert inputs.cost_of_debt.kind == "computed"
    assert "Aproximación" in inputs.cost_of_debt.rationale


# 8. Nominalidad: una tasa real se rechaza.
def test_real_rate_is_rejected():
    rate = Assumption(value=0.02, kind="observed", source="x", as_of=date(2026, 1, 1), nominal=False)
    with pytest.raises(InputError, match="tasa real"):
        check_rate("tasa libre de riesgo", rate)


# 9. Trazabilidad: fuente, fecha y justificación obligatorias.
def test_untraceable_inputs_are_rejected():
    with pytest.raises(InputError, match="no tiene fecha"):
        check_rate("x", Assumption(value=0.05, kind="observed", source="s"))
    with pytest.raises(InputError, match="no tiene fuente"):
        check_rate("x", Assumption(value=0.05, kind="observed", as_of=date(2026, 1, 1)))
    with pytest.raises(InputError, match="sin justificación"):
        check_rate("x", Assumption(value=0.06, kind="manual_assumption", as_of=date(2026, 1, 1)))


def test_manual_assumption_passes_and_is_marked():
    rate = supuestos.to_assumption(supuestos.EQUITY_RISK_PREMIUM)
    check_rate("prima", rate)
    assert rate.kind == "manual_assumption" and rate.source is None and rate.rationale


def test_registered_market_rates_are_observed_and_sourced():
    for cur in ("CLP", "USD"):
        r = supuestos.REGISTERED_RISK_FREE[cur]
        assert r.value and r.source and r.as_of == date(2026, 12, 7)
        assert supuestos.to_assumption(r).kind == "observed"
    assert supuestos.to_assumption(supuestos.EQUITY_RISK_PREMIUM).kind == "manual_assumption"


def test_date_gap_is_reported():
    assert date_gap_note(date(2026, 12, 10), date(2025, 12, 31)) is not None
    assert date_gap_note(date(2026, 1, 15), date(2025, 12, 31)) is None
    assert date_gap_note(None, date(2025, 12, 31)) is None


# 10. Regresión: la valorización sigue igual con las tasas de prueba (ver test_fixes y test_dcf).
def test_missing_terminal_growth_currency_is_blocked_not_zero():
    assert supuestos.terminal_growth("EUR").value is None

"""Cierre de la Fase 3: Ke/WACC, caché reproducible, trazabilidad cambiaria, potencial oculto y API."""

from __future__ import annotations

import os
import sys

import pytest

from app.providers.yahoo import YahooFinanceProvider
from app.storage import db, repository as repo
from app.valuation import service
from app.valuation.wacc import capm, compute_wacc, default_wacc_inputs
sys.path.insert(0, os.path.dirname(__file__))  # test_fixes.py vive en esta carpeta
from test_fixes import TICKER, api, temp_db, url  # noqa: F401  (fixtures y helpers de la API)


def test_ke_and_wacc_follow_the_formulas():
    # rf CLP de prueba = 5%, ERP = 6%, beta = 1 (supuesto)
    assert capm(0.05, 1.0, 0.06) == pytest.approx(0.11)
    inputs = default_wacc_inputs(beta_value=None, beta_obs=None, beta_r2=None,
                                 interest_expense=60.0, total_debt=1000.0, market_cap=3000.0,
                                 tax_rate_effective=0.25)
    # Ke = 11%, Kd = 6%, E/(D+E) = 0,75, D/(D+E) = 0,25
    assert compute_wacc(inputs).wacc == pytest.approx(0.75 * 0.11 + 0.25 * 0.06 * (1 - 0.25))


def test_usd_inputs_use_usd_rate():
    usd = default_wacc_inputs(beta_value=None, beta_obs=None, beta_r2=None, interest_expense=None,
                              total_debt=None, market_cap=None, tax_rate_effective=None,
                              currency="USD")
    assert usd.risk_free_rate.currency == "USD" and usd.risk_free_rate.value == pytest.approx(0.04)


def test_quote_is_fetched_once_and_then_reused(monkeypatch, temp_db):  # noqa: F811
    calls = []

    def fake(self, symbol):
        calls.append(symbol)
        return {"price": 3938.0, "shares_outstanding": 473_289_301, "market_cap": 1.0}

    monkeypatch.setattr(YahooFinanceProvider, "fetch_quote", fake)
    with db.session() as conn:
        first = service._quote(conn, "ANDINA-A.SN")
        second = service._quote(conn, "ANDINA-A.SN")
    assert first[0] == second[0]
    assert len(calls) == 1  # dos ejecuciones con los mismos datos dan lo mismo


def test_fx_note_identifies_rate_date_and_source(temp_db):  # noqa: F811
    with db.session() as conn:
        conn.execute("INSERT INTO macro_series (code, date, value, unit, source, retrieved_at, priority)"
                     " VALUES ('dolar', '2026-12-10', 900.5, 'CLP', 'Fuente de prueba', 'x', 1)")
        note = service._fx_note(conn, "USD")
        assert service._fx_note(conn, "CLP") is None
    assert "900.50" in note and "2026-12-10" in note and "Fuente de prueba" in note
    assert "No es el tipo de la fecha de valorización" in note


def test_upside_is_hidden_when_price_date_is_not_comparable(api):  # noqa: F811
    with db.session() as conn:
        fiscal_end = service.load_panel(conn, TICKER, "annual").periods[-1].end_date
        repo.save_quote(conn, TICKER, {"price": 4000.0, "market_cap": 1.0, "shares_outstanding": 1},
                        "2026-12-10T12:00:00")
        result, _, warnings = service.value_ticker(conn, TICKER)
    assert fiscal_end.year == 2025
    assert result.upside is None
    assert any("Potencial oculto" in w for w in warnings)
    assert any("Fecha de valorización" in w for w in warnings)


def test_upside_is_shown_when_dates_are_comparable(api):  # noqa: F811
    with db.session() as conn:
        fiscal_end = service.load_panel(conn, TICKER, "annual").periods[-1].end_date
        repo.save_quote(conn, TICKER, {"price": 4000.0, "market_cap": 1.0, "shares_outstanding": 1},
                        f"{fiscal_end.isoformat()}T12:00:00")
        result, _, warnings = service.value_ticker(conn, TICKER)
    assert result.upside is not None
    assert not any("Potencial oculto" in w for w in warnings)


def test_api_sends_warnings_and_assumption_kinds(api):  # noqa: F811
    body = api.post(url("valuation/dcf"), json={}).json()
    assert any("Fecha de valorización" in w for w in body["warnings"])
    params = api.get(url("valuation/defaults")).json()["wacc_parameters"]
    rf = params["risk_free_rate"]
    assert rf["kind"] == "observed" and rf["currency"] == "CLP" and rf["source"]
    assert params["equity_risk_premium"]["kind"] == "manual_assumption"

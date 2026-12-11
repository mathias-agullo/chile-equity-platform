"""Series de acciones (Andina, SQM), benchmark sin la empresa analizada y beta."""

from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app.analytics import market
from app.domain.catalog import SHARE_STRUCTURES
from app.domain.models import MarketSnapshot
from app.valuation import service
from app.valuation.wacc import default_wacc_inputs

ANDINA, SQM = "ANDINA-B.SN", "SQM-B.SN"


def test_andina_value_per_series_b_share():
    s = SHARE_STRUCTURES[ANDINA]
    equity = 1_780_286_000_000.0
    per_b = equity / s.equivalent
    per_a = per_b / s.classes["B"][1]
    # todas las series juntas suman exactamente el patrimonio, y B vale 10% más que A
    assert per_a * s.classes["A"][0] + per_b * s.classes["B"][0] == pytest.approx(equity)
    assert per_b == pytest.approx(per_a * 1.10)
    assert s.total == 946_570_604
    # el error original: dividir todo el patrimonio por la serie B casi duplicaba el valor
    assert equity / s.classes["B"][0] / per_b == pytest.approx(1.909, abs=0.001)


def test_sqm_series_share_equally():
    s = SHARE_STRUCTURES[SQM]
    assert s.equivalent == s.total == 285_637_808


@pytest.mark.parametrize("ticker", [ANDINA, SQM])
def test_valuation_uses_all_series(monkeypatch, ticker):
    structure = SHARE_STRUCTURES[ticker]
    snapshot = MarketSnapshot(ticker=ticker, market_cap=1e12,
                              shares_outstanding=structure.classes["B"][0])
    monkeypatch.setattr(service.repo, "load_prices", lambda c, t: pd.DataFrame({"close": [1.0]}))
    monkeypatch.setattr(service, "market_snapshot_for", lambda c, t: snapshot)
    monkeypatch.setattr(service, "_tpm", lambda c: (4.5, "2026-01-01"))
    panel = SimpleNamespace(currency="CLP", get=lambda item, i: 1e11 if item == "total_debt" else None)
    out = service._market_and_wacc(None, ticker, panel, 0,
                                   SimpleNamespace(end_date=date(2025, 12, 31)),
                                   0.27, "computed", [])
    shares, kind, note, source = out[4:]
    assert shares == pytest.approx(structure.equivalent)
    assert kind == "computed" and "serie A" in note and source == structure.source


def _prices(seed: int) -> pd.DataFrame:
    index = pd.bdate_range("2024-01-01", periods=200)
    returns = np.random.default_rng(seed).normal(0, 0.01, len(index))
    return pd.DataFrame({"adj_close": 100 * np.cumprod(1 + returns)}, index=index)


def test_benchmark_excludes_the_company(monkeypatch, tmp_path):
    frames = {c.ticker: _prices(i) for i, c in enumerate(service.COMPANIES)}
    monkeypatch.setattr(service, "IPSA_FILE", tmp_path / "no_existe.csv")
    monkeypatch.setattr(service.repo, "load_prices", lambda c, t: frames[t])
    before = service.benchmark_series(None, exclude=ANDINA)
    frames[ANDINA] = _prices(999)
    pd.testing.assert_series_equal(service.benchmark_series(None, exclude=ANDINA), before)
    assert not service.benchmark_series(None).equals(before)
    assert before.name.endswith(f"sin {ANDINA}")


def test_ipsa_file_replaces_the_proxy(monkeypatch, tmp_path):
    path = tmp_path / "ipsa.csv"
    frame = _prices(1)
    pd.DataFrame({"date": frame.index, "close": frame["adj_close"], "source": "prueba"}).to_csv(
        path, index=False)
    monkeypatch.setattr(service, "IPSA_FILE", path)
    assert service.benchmark_series(None, exclude=ANDINA).name == "IPSA (prueba)"


def test_ipsa_file_with_monthly_data_is_rejected(monkeypatch, tmp_path):
    path = tmp_path / "ipsa.csv"
    path.write_text("date,close,source\n2025-01-31,1,x\n2025-02-28,2,x\n2025-03-31,3,x\n")
    monkeypatch.setattr(service, "IPSA_FILE", path)
    with pytest.raises(ValueError):
        service.benchmark_series(None)


def test_beta_needs_enough_observations():
    series = _prices(2)["adj_close"]
    assert market.beta(series.iloc[:50], series)["beta"] is None
    full = market.beta(series, series)
    assert full["beta"] == pytest.approx(1.0)
    assert (full["observations"], full["start"], full["end"]) == (
        199, series.index[1].date().isoformat(), series.index[-1].date().isoformat())


def _wacc(beta, r2):
    return default_wacc_inputs(
        beta_value=beta, beta_obs=500, beta_r2=r2, interest_expense=None, total_debt=None,
        market_cap=None, tax_rate_effective=None, tpm_percent=4.5, tpm_date=None).beta


def test_r2_threshold_is_not_rounded():
    assert _wacc(0.8, 0.196).kind == "assumption_default"  # redondeado a 0,20 pasaba
    assert _wacc(0.8, 0.201).value == 0.8


@pytest.mark.parametrize("beta,r2", [(None, None), (0.8, 0.05), (6.0, 0.6)])
def test_default_beta_is_labelled_as_assumption(beta, r2):
    result = _wacc(beta, r2)
    assert result.value == 1.0 and result.kind == "assumption_default"
    assert result.rationale.startswith("SUPUESTO, no estimación")


def test_market_cap_prices_each_series():
    s = SHARE_STRUCTURES[ANDINA]
    cap, note = s.market_cap({"A": 3938.0, "B": 4735.0}, 4735.0)
    assert cap == 473_289_301 * 3938 + 473_281_303 * 4735
    assert cap < s.total * 4735 and "cada serie" in note


def test_market_cap_without_series_a_price_says_so():
    s = SHARE_STRUCTURES[ANDINA]
    cap, note = s.market_cap({"A": None, "B": 4735.0}, 4735.0)
    assert cap == s.total * 4735 and note.startswith("LIMITACIÓN")
    assert s.market_cap({}, None)[0] is None


@pytest.mark.parametrize("ticker,price_a", [(ANDINA, 3938.0), (SQM, 46950.0)])
def test_snapshot_market_cap_fetches_series_a(monkeypatch, ticker, price_a):
    s = SHARE_STRUCTURES[ticker]
    monkeypatch.setattr(service, "_quote", lambda c, symbol: (
        {"price": price_a if symbol == s.symbols["A"] else 1.0}, None))
    cap, _ = service._series_market_cap(None, ticker, {"price": 5000.0}, 1.0)
    assert cap == s.classes["A"][0] * price_a + s.classes["B"][0] * 5000.0

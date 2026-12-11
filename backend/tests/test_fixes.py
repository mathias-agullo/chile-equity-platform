"""Regresiones de la auditoría: guardado, importación, descargas y cotización.

Usan una base temporal y proveedores falsos: sin red y sin la base real.
"""

from __future__ import annotations

import pandas as pd
import pytest

from app.api.deps import get_conn
from app.core import cache
from app.ingest import pipeline
from app.providers.base import RawPeriod, RawStatements
from app.providers.manual import ManualStatementProvider
from app.providers.yahoo import YahooFinanceProvider
from app.storage import db, repository as repo
from app.valuation import service

TICKER = "CCU.SN"
HEADER = "ticker,period_end,fiscal_year,fiscal_period,statement,item,value,currency,source\n"


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    db.init_db()
    with db.session() as conn:
        pipeline.seed_catalog(conn)
    cache.clear()


class FakeProvider:
    name = "yahoo_finance"

    def __init__(self, labels, currency="CLP"):
        self.labels, self.currency = labels, currency

    def fetch_statements(self, ticker, period_type):
        period = RawPeriod(end_date="2025-12-31", fiscal_year=2025, fiscal_period="FY",
                           currency=self.currency, labels=self.labels)
        return RawStatements(ticker=ticker, provider=self.name, source_url=None,
                             retrieved_at="2026-01-01", periods=[period], notes=[])


def ingest(labels, currency="CLP"):
    with db.session() as conn:
        return pipeline.ingest_statements(conn, TICKER, "annual", FakeProvider(labels, currency))


def row(item, value, statement="IS", currency="CLP"):
    return f"{TICKER},2025-12-31,2025,FY,{statement},{item},{value},{currency},prueba"


def csv_file(tmp_path, *lines):
    path = tmp_path / "m.csv"
    path.write_text(HEADER + "".join(line + "\n" for line in lines), encoding="utf-8")
    return str(path)


def import_csv(tmp_path, *lines):
    with db.session() as conn:
        return pipeline.import_manual_file(conn, csv_file(tmp_path, *lines))


def stored():
    with db.session() as conn:
        return repo.stored_period(conn, TICKER, "annual", 2025, "FY")


def test_api_connection_commits():
    dependency = get_conn()
    next(dependency).execute("INSERT INTO quotes VALUES ('X', '{}', 'hoy')")
    next(dependency, None)
    with db.session() as other:
        assert repo.load_quote(other, "X")[1] == "hoy"


def test_manual_row_keeps_the_rest_and_rederives(tmp_path):
    ingest({"Total Revenue": 1000.0, "EBIT": 100.0, "Total Assets": 5000.0})
    assert import_csv(tmp_path, row("depreciation_amortization", "50"))["status"] == "ok"
    facts = stored()[1]
    assert facts["revenue"].value == 1000 and facts["total_assets"].value == 5000
    assert facts["revenue"].source == "yahoo_finance"
    assert facts["depreciation_amortization"].source == "manual_import"
    assert facts["ebitda"].value == 150


def test_manual_items_without_alias_survive_and_beat_yahoo(tmp_path):
    import_csv(tmp_path, row("total_debt", "700", "BS"), row("revenue", "900"))
    ingest({"Total Revenue": 1000.0})
    facts = stored()[1]
    assert facts["total_debt"].value == 700
    assert facts["revenue"].value == 900


def test_partial_download_keeps_data_and_currency():
    ingest({"Total Revenue": 1000.0, "Total Assets": 5000.0})
    ingest({"Total Revenue": 1100.0}, currency=None)
    currency, facts = stored()
    assert currency == "CLP"
    assert facts["total_assets"].value == 5000 and facts["revenue"].value == 1100


def test_other_currency_is_not_mixed(tmp_path):
    ingest({"Total Revenue": 1000.0})
    assert ingest({"Total Revenue": 1.0}, currency="USD")["status"] == "partial"
    assert import_csv(tmp_path, row("revenue", "2", currency="USD"))["status"] == "rejected"
    assert stored()[1]["revenue"].value == 1000


@pytest.mark.parametrize("text,value", [("1234.5", 1234.5), ("1234,5", 1234.5),
                                        ("-1234567", -1234567.0), ("0.125", 0.125)])
def test_csv_numbers(tmp_path, text, value):
    parsed = ManualStatementProvider().parse_csv(csv_file(tmp_path, row("revenue", f'"{text}"')))
    assert parsed.rows[0]["value"] == value


@pytest.mark.parametrize("text", ["1.234", "1.234.567", "1,234", "abc", ""])
def test_csv_rejects_ambiguous_numbers(tmp_path, text):
    path = csv_file(tmp_path, row("revenue", f'"{text}"'))
    assert not ManualStatementProvider().parse_csv(path).ok


def test_saved_quote_is_used_when_yahoo_fails(monkeypatch):
    prices = pd.DataFrame({"close": [10.0], "adj_close": [10.0], "high": [10.0],
                           "low": [10.0], "volume": [1.0]},
                          index=pd.DatetimeIndex(["2026-01-02"]))
    monkeypatch.setattr(repo, "load_prices", lambda conn, ticker: prices)
    monkeypatch.setattr(YahooFinanceProvider, "fetch_quote",
                        lambda self, t: {"shares_outstanding": 100, "market_cap": 1000})
    with db.session() as conn:
        service.market_snapshot_for(conn, TICKER)

    def down(self, t):
        raise RuntimeError("sin red")

    monkeypatch.setattr(YahooFinanceProvider, "fetch_quote", down)
    cache.clear()
    with db.session() as conn:
        snapshot = service.market_snapshot_for(conn, TICKER)
    assert snapshot.shares_outstanding == 100 and snapshot.market_cap == 1000


# -- hallazgos 8 a 19 --------------------------------------------------------
@pytest.fixture
def api(monkeypatch):
    """API con CCU cargada a mano: sin D&A, por lo que usa el FCFF observado."""
    from fastapi.testclient import TestClient

    from app.main import app

    labels = {"Total Revenue": 1000.0, "Operating Cash Flow": 200.0, "Capital Expenditure": -50.0,
              "total_debt": 300.0, "Cash And Cash Equivalents": 100.0,
              "Stockholders Equity": 800.0}
    ingest(labels)
    with db.session() as conn:
        index = pd.bdate_range("2025-01-01", periods=90)
        frame = pd.DataFrame({c: 10.0 for c in ("open", "high", "low", "close", "adj_close", "volume")},
                             index=index)
        repo.save_prices(conn, TICKER, frame, "prueba")
        conn.execute("INSERT INTO macro_series (code, date, value, unit, source, retrieved_at, priority)"
                     " VALUES ('tpm', '2025-01-01', 5.0, '%', 'x', 'x', 1)")
    monkeypatch.setattr(YahooFinanceProvider, "fetch_quote",
                        lambda self, t: {"shares_outstanding": 100, "market_cap": 1000})
    with TestClient(app) as client:
        yield client


def url(path):
    return f"/api/companies/{TICKER}/{path}"


def test_screen_and_report_agree_without_da(api):
    assert api.get(url("valuation/defaults")).json()["supported"]
    sections = api.get(url("report")).json()["sections"]
    valuation = next(s for s in sections if s["id"] == "valorizacion")
    assert valuation["blocks"][0]["kind"] == "calculation"


def test_market_page_shows_market_cap(api):
    assert api.get(url("market")).json()["snapshot"]["market_cap"] == 1000


def test_model_without_margin_hides_it_and_marks_base(api):
    matrices = api.post(url("valuation/sensitivity?matrix=all"), json={}).json()["matrices"]
    assert [m["col_param"] for m in matrices] == ["terminal_growth"]
    assert matrices[0]["base_cell"] is not None
    scenarios = api.post(url("valuation/scenarios"), json={}).json()["scenarios"]
    assert all(s["ebitda_margin"] is None and "margen" not in s["description"] for s in scenarios)


@pytest.mark.parametrize("endpoint", ["dcf", "sensitivity", "scenarios"])
def test_huge_horizon_is_rejected(api, endpoint):
    reply = api.post(url(f"valuation/{endpoint}"), json={"dcf": {"projection_years": 200000}})
    assert reply.status_code == 422


def test_future_macro_value_is_not_current():
    with db.session() as conn:
        conn.executemany(
            "INSERT INTO macro_series (code, date, value, unit, source, retrieved_at, priority)"
            " VALUES ('uf', ?, ?, 'CLP', 'x', 'x', 1)",
            [("2020-01-01", 1.0), ("2999-01-01", 2.0)])
        assert repo.macro_latest(conn)["uf"]["value"] == 1.0


def test_missing_cash_leaves_net_debt_unavailable():
    ingest({"Total Revenue": 1.0, "total_debt": 300.0})
    assert stored()[1]["net_debt"].value is None


def test_ebitda_is_the_same_everywhere(api):
    ingest({"EBITDA": 150.0})  # solo reportado
    assert api.get(url("summary")).json()["latest_period"]["ebitda"] == 150


def test_template_is_valid():
    from pathlib import Path

    template = Path(__file__).parents[2] / "docs" / "plantillas" / "eeff_manual.csv"
    assert ManualStatementProvider().parse_csv(template).errors == []

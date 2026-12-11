"""Repositorio: todo el acceso a datos pasa por aquí.

La lógica financiera nunca consulta SQL: recibe estructuras ya cargadas
(``FinancialPanel``) para que los cálculos sean testeables y determinísticos.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable

import pandas as pd

from app.domain.enums import DataStatus, PeriodType, StatementScope
from app.domain.models import Company, Fact, PeriodMeta
from app.providers.base import MacroPoint


# ---------------------------------------------------------------------------
# Empresas
# ---------------------------------------------------------------------------
def upsert_company(conn: sqlite3.Connection, company: dict[str, Any]) -> None:
    conn.execute(
        """
        INSERT INTO companies (ticker, name, legal_name, rut, rut_verified, rut_source,
            sector, industry, industry_group, exchange, reporting_currency, website,
            is_financial, description, notes_json, catalog_source, updated_at)
        VALUES (:ticker, :name, :legal_name, :rut, :rut_verified, :rut_source,
            :sector, :industry, :industry_group, :exchange, :reporting_currency, :website,
            :is_financial, :description, :notes_json, :catalog_source, :updated_at)
        ON CONFLICT(ticker) DO UPDATE SET
            name=excluded.name, legal_name=excluded.legal_name, rut=excluded.rut,
            rut_verified=excluded.rut_verified, rut_source=excluded.rut_source,
            sector=excluded.sector, industry=excluded.industry,
            industry_group=excluded.industry_group, exchange=excluded.exchange,
            reporting_currency=excluded.reporting_currency, website=excluded.website,
            is_financial=excluded.is_financial, description=excluded.description,
            notes_json=excluded.notes_json, updated_at=excluded.updated_at
        """,
        {
            **company,
            "rut_verified": int(company.get("rut_verified", False)),
            "is_financial": int(company.get("is_financial", False)),
            "notes_json": json.dumps(company.get("notes", []), ensure_ascii=False),
        },
    )


def get_company_rows(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM companies ORDER BY name").fetchall()


def get_company_row(conn: sqlite3.Connection, ticker: str) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM companies WHERE ticker = ?", (ticker,)).fetchone()


def company_coverage(conn: sqlite3.Connection, ticker: str) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT COUNT(*) AS n, MIN(end_date) AS first, MAX(end_date) AS last
        FROM periods WHERE ticker = ? AND period_type = 'annual'
        """,
        (ticker,),
    ).fetchone()
    last_ingest = conn.execute(
        "SELECT MAX(finished_at) AS ts FROM ingest_runs WHERE ticker = ? AND status IN ('ok','partial')",
        (ticker,),
    ).fetchone()
    return {
        "periods_available": row["n"] if row else 0,
        "first_period": row["first"] if row else None,
        "last_period": row["last"] if row else None,
        "last_ingest": last_ingest["ts"] if last_ingest else None,
    }


def build_company(row: sqlite3.Row, coverage: dict[str, Any]) -> Company:
    n = coverage.get("periods_available") or 0
    if n >= 5:
        status = DataStatus.OK
    elif n > 0:
        status = DataStatus.PARTIAL
    else:
        status = DataStatus.FAILED
    return Company(
        ticker=row["ticker"],
        name=row["name"],
        legal_name=row["legal_name"],
        rut=row["rut"],
        rut_verified=bool(row["rut_verified"]),
        rut_source=row["rut_source"],
        sector=row["sector"],
        industry=row["industry"],
        industry_group=row["industry_group"],
        exchange=row["exchange"],
        reporting_currency=row["reporting_currency"],
        website=row["website"],
        is_financial=bool(row["is_financial"]),
        description=row["description"] or "",
        notes=json.loads(row["notes_json"] or "[]"),
        periods_available=n,
        first_period=coverage.get("first_period"),
        last_period=coverage.get("last_period"),
        last_ingest=coverage.get("last_ingest"),
        data_status=status,
    )


# ---------------------------------------------------------------------------
# Períodos y hechos
# ---------------------------------------------------------------------------
def upsert_period(
    conn: sqlite3.Connection,
    period: PeriodMeta,
    facts: dict[str, dict[str, Fact]],
) -> int:
    conn.execute(
        """
        INSERT INTO periods (ticker, period_type, fiscal_year, fiscal_period, end_date,
            currency, statement_scope, status, source, source_url, retrieved_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(ticker, period_type, fiscal_year, fiscal_period, statement_scope)
        DO UPDATE SET
            end_date=excluded.end_date, currency=excluded.currency, status=excluded.status,
            source=excluded.source, source_url=excluded.source_url,
            retrieved_at=excluded.retrieved_at
        """,
        (
            period.ticker, period.period_type.value, period.fiscal_year, period.fiscal_period,
            period.end_date.isoformat(), period.currency, period.statement_scope.value,
            period.status.value, period.source, period.source_url, period.retrieved_at,
        ),
    )
    # ``cursor.lastrowid`` no es fiable con ``ON CONFLICT DO UPDATE``: en SQLite
    # una actualización no cambia el último rowid insertado, por lo que puede
    # devolver el id de otra tabla. Siempre se resuelve el id con una consulta.
    row = conn.execute(
        """SELECT id FROM periods WHERE ticker=? AND period_type=? AND fiscal_year=?
           AND fiscal_period=? AND statement_scope=?""",
        (period.ticker, period.period_type.value, period.fiscal_year,
         period.fiscal_period, period.statement_scope.value),
    ).fetchone()
    if row is None:  # pragma: no cover - defensivo
        raise RuntimeError("No se pudo resolver el período insertado.")
    period_id = int(row["id"])

    conn.execute("DELETE FROM financial_facts WHERE period_id = ?", (period_id,))
    rows = []
    for statement, items in facts.items():
        for item, fact in items.items():
            rows.append(
                (
                    period_id, statement, item, fact.value, fact.unit,
                    int(fact.is_derived), fact.formula, fact.raw_label, fact.source,
                )
            )
    conn.executemany(
        """INSERT INTO financial_facts (period_id, statement, item, value, unit,
           is_derived, formula, raw_label, source) VALUES (?,?,?,?,?,?,?,?,?)""",
        rows,
    )
    return period_id


def stored_period(
    conn: sqlite3.Connection, ticker: str, period_type: str, fiscal_year: int,
    fiscal_period: str, scope: str = "consolidated",
) -> tuple[str | None, dict[str, Fact]]:
    """Moneda y partidas ya guardadas de un período (vacío si no existe)."""
    row = conn.execute(
        """SELECT id, currency FROM periods WHERE ticker=? AND period_type=? AND fiscal_year=?
           AND fiscal_period=? AND statement_scope=?""",
        (ticker, period_type, fiscal_year, fiscal_period, scope),
    ).fetchone()
    if row is None:
        return None, {}
    rows = conn.execute("SELECT * FROM financial_facts WHERE period_id=?", (row["id"],))
    return row["currency"], {
        r["item"]: Fact(item=r["item"], value=r["value"], unit=r["unit"],
                        is_derived=bool(r["is_derived"]), formula=r["formula"],
                        raw_label=r["raw_label"], source=r["source"])
        for r in rows
    }


def save_quote(conn: sqlite3.Connection, ticker: str, quote: dict, retrieved_at: str) -> None:
    conn.execute("INSERT OR REPLACE INTO quotes VALUES (?, ?, ?)",
                 (ticker, json.dumps(quote), retrieved_at))
    conn.commit()  # no retener el bloqueo de escritura mientras se consulta la red


def load_quote(conn: sqlite3.Connection, ticker: str) -> tuple[dict, str | None]:
    row = conn.execute("SELECT * FROM quotes WHERE ticker=?", (ticker,)).fetchone()
    return (json.loads(row["quote_json"]), row["retrieved_at"]) if row else ({}, None)


def list_periods(
    conn: sqlite3.Connection, ticker: str, period_type: str = "annual"
) -> list[PeriodMeta]:
    rows = conn.execute(
        """SELECT * FROM periods WHERE ticker=? AND period_type=? ORDER BY end_date""",
        (ticker, period_type),
    ).fetchall()
    return [
        PeriodMeta(
            id=r["id"], ticker=r["ticker"], period_type=PeriodType(r["period_type"]),
            fiscal_year=r["fiscal_year"], fiscal_period=r["fiscal_period"],
            end_date=date.fromisoformat(r["end_date"]), currency=r["currency"],
            statement_scope=StatementScope(r["statement_scope"]),
            source=r["source"], source_url=r["source_url"],
            retrieved_at=r["retrieved_at"], status=DataStatus(r["status"]),
        )
        for r in rows
    ]


def load_facts_detail(conn: sqlite3.Connection, period_ids: Iterable[int]) -> list[sqlite3.Row]:
    ids = list(period_ids)
    if not ids:
        return []
    placeholders = ",".join("?" * len(ids))
    return conn.execute(
        f"""SELECT period_id, statement, item, value, unit, is_derived, formula,
                   raw_label, source FROM financial_facts WHERE period_id IN ({placeholders})""",
        ids,
    ).fetchall()


def load_facts_frame(conn: sqlite3.Connection, period_ids: Iterable[int]) -> pd.DataFrame:
    ids = list(period_ids)
    if not ids:
        return pd.DataFrame()
    placeholders = ",".join("?" * len(ids))
    rows = conn.execute(
        f"SELECT period_id, item, value FROM financial_facts WHERE period_id IN ({placeholders})",
        ids,
    ).fetchall()
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame([dict(r) for r in rows])
    return frame.pivot_table(index="item", columns="period_id", values="value", aggfunc="first")


# ---------------------------------------------------------------------------
# Precios
# ---------------------------------------------------------------------------
def save_prices(conn: sqlite3.Connection, ticker: str, frame: pd.DataFrame, source: str) -> int:
    rows = []
    for idx, row in frame.iterrows():
        day = idx.date().isoformat() if hasattr(idx, "date") else str(idx)[:10]
        rows.append(
            (
                ticker, day,
                _num(row.get("open")), _num(row.get("high")), _num(row.get("low")),
                _num(row.get("close")), _num(row.get("adj_close")), _num(row.get("volume")),
                source,
            )
        )
    conn.executemany(
        """INSERT INTO prices (ticker, date, open, high, low, close, adj_close, volume, source)
           VALUES (?,?,?,?,?,?,?,?,?)
           ON CONFLICT(ticker, date) DO UPDATE SET
             open=excluded.open, high=excluded.high, low=excluded.low,
             close=excluded.close, adj_close=excluded.adj_close, volume=excluded.volume""",
        rows,
    )
    return len(rows)


def load_prices(conn: sqlite3.Connection, ticker: str, start: str | None = None) -> pd.DataFrame:
    query = "SELECT date, open, high, low, close, adj_close, volume FROM prices WHERE ticker=?"
    params: list[Any] = [ticker]
    if start:
        query += " AND date >= ?"
        params.append(start)
    frame = pd.read_sql_query(query + " ORDER BY date", conn, params=params)
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.set_index("date")


# ---------------------------------------------------------------------------
# Macroeconomía
# ---------------------------------------------------------------------------
SOURCE_PRIORITY = {"bcch_si3": 30, "cmf": 20, "yahoo_finance": 10, "mindicador": 5}


def upsert_macro(conn: sqlite3.Connection, points: list[MacroPoint], retrieved_at: str) -> int:
    rows = []
    for p in points:
        rows.append(
            (
                p.code, p.date, p.value, p.unit, p.source, p.source_url,
                retrieved_at, SOURCE_PRIORITY.get(p.source, 0),
            )
        )
    # No sobrescribir una fuente de mayor prioridad con una de menor prioridad.
    conn.executemany(
        """INSERT INTO macro_series (code, date, value, unit, source, source_url, retrieved_at, priority)
           VALUES (?,?,?,?,?,?,?,?)
           ON CONFLICT(code, date) DO UPDATE SET
             value=excluded.value, unit=excluded.unit, source=excluded.source,
             source_url=excluded.source_url, retrieved_at=excluded.retrieved_at,
             priority=excluded.priority
           WHERE excluded.priority >= macro_series.priority""",
        rows,
    )
    return len(rows)


def load_macro(conn: sqlite3.Connection, code: str, start: str | None = None) -> pd.DataFrame:
    query = "SELECT date, value, unit, source FROM macro_series WHERE code=?"
    params: list[Any] = [code]
    if start:
        query += " AND date >= ?"
        params.append(start)
    frame = pd.read_sql_query(query + " ORDER BY date", conn, params=params)
    if frame.empty:
        return frame
    frame["date"] = pd.to_datetime(frame["date"])
    return frame.set_index("date")


def macro_latest(conn: sqlite3.Connection) -> dict[str, dict]:
    rows = conn.execute(
        """
        SELECT m.code, m.date, m.value, m.unit, m.source
        FROM macro_series m
        JOIN (SELECT code, MAX(date) AS d FROM macro_series
              WHERE date <= date('now', 'localtime')  -- la UF se publica por adelantado
              GROUP BY code) last
          ON m.code = last.code AND m.date = last.d
        """
    ).fetchall()
    return {
        r["code"]: {
            "code": r["code"], "date": r["date"], "value": r["value"],
            "unit": r["unit"], "source": r["source"],
        }
        for r in rows
    }


# ---------------------------------------------------------------------------
# Tipos de cambio
# ---------------------------------------------------------------------------
def upsert_fx(conn: sqlite3.Connection, pair: str, points: list[tuple[str, float]],
              source: str, retrieved_at: str) -> int:
    conn.executemany(
        """INSERT INTO fx_rates (pair, date, rate, source, retrieved_at) VALUES (?,?,?,?,?)
           ON CONFLICT(pair, date) DO UPDATE SET rate=excluded.rate, source=excluded.source""",
        [(pair, d, r, source, retrieved_at) for d, r in points],
    )
    return len(points)


# ---------------------------------------------------------------------------
# Auditoría de ingestas
# ---------------------------------------------------------------------------
def log_ingest(
    conn: sqlite3.Connection,
    *,
    provider: str,
    ticker: str | None,
    dataset: str,
    status: str,
    started_at: str,
    finished_at: str,
    records: int = 0,
    message: str | None = None,
    issues: list[dict] | None = None,
) -> None:
    conn.execute(
        """INSERT INTO ingest_runs (provider, ticker, dataset, status, started_at,
           finished_at, records, message, issues_json) VALUES (?,?,?,?,?,?,?,?,?)""",
        (provider, ticker, dataset, status, started_at, finished_at, records, message,
         json.dumps(issues or [], ensure_ascii=False)),
    )


def recent_ingests(conn: sqlite3.Connection, limit: int = 30) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM ingest_runs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [dict(r) for r in rows]


def latest_ingest(conn: sqlite3.Connection, ticker: str, dataset: str) -> dict | None:
    row = conn.execute(
        """SELECT * FROM ingest_runs WHERE ticker=? AND dataset=? AND status IN ('ok','partial')
           ORDER BY id DESC LIMIT 1""",
        (ticker, dataset),
    ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# Valorizaciones guardadas
# ---------------------------------------------------------------------------
def save_valuation(
    conn: sqlite3.Connection, ticker: str, model: str, currency: str | None,
    assumptions: dict, result: dict,
) -> int:
    from app.providers.base import utc_now

    cur = conn.execute(
        """INSERT INTO valuations (ticker, model, created_at, currency,
           assumptions_json, result_json) VALUES (?,?,?,?,?,?)""",
        (ticker, model, utc_now(), currency,
         json.dumps(assumptions, ensure_ascii=False), json.dumps(result, ensure_ascii=False)),
    )
    return int(cur.lastrowid or 0)


def list_valuations(conn: sqlite3.Connection, ticker: str, limit: int = 20) -> list[dict]:
    rows = conn.execute(
        """SELECT id, ticker, model, created_at, currency, assumptions_json, result_json
           FROM valuations WHERE ticker=? ORDER BY id DESC LIMIT ?""",
        (ticker, limit),
    ).fetchall()
    return [
        {
            "id": r["id"], "ticker": r["ticker"], "model": r["model"],
            "created_at": r["created_at"], "currency": r["currency"],
            "assumptions": json.loads(r["assumptions_json"]),
            "result": json.loads(r["result_json"]),
        }
        for r in rows
    ]


def _num(value: Any) -> float | None:
    try:
        if value is None or pd.isna(value):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

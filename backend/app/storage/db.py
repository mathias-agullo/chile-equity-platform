"""Capa de persistencia SQLite.

SQLite se usa en desarrollo y para instancias de un solo usuario. El esquema es
compatible con PostgreSQL salvo por ``AUTOINCREMENT`` y los tipos; la capa de
repositorio aísla el SQL para permitir el cambio sin tocar la lógica de negocio.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import DB_PATH

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS companies (
    ticker              TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    legal_name          TEXT NOT NULL,
    rut                 TEXT,
    rut_verified        INTEGER NOT NULL DEFAULT 0,
    rut_source          TEXT,
    sector              TEXT NOT NULL,
    industry            TEXT NOT NULL,
    industry_group      TEXT NOT NULL,
    exchange            TEXT NOT NULL,
    reporting_currency  TEXT NOT NULL,
    website             TEXT,
    is_financial        INTEGER NOT NULL DEFAULT 0,
    description         TEXT,
    notes_json          TEXT,
    catalog_source      TEXT NOT NULL DEFAULT 'catalogo_manual',
    updated_at          TEXT
);

CREATE TABLE IF NOT EXISTS periods (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker              TEXT NOT NULL REFERENCES companies(ticker),
    period_type         TEXT NOT NULL,
    fiscal_year         INTEGER NOT NULL,
    fiscal_period       TEXT NOT NULL,
    end_date            TEXT NOT NULL,
    currency            TEXT,
    statement_scope     TEXT NOT NULL DEFAULT 'consolidated',
    revenue_basis       TEXT,
    status              TEXT NOT NULL DEFAULT 'ok',
    source              TEXT NOT NULL,
    source_url          TEXT,
    retrieved_at        TEXT NOT NULL,
    UNIQUE (ticker, period_type, fiscal_year, fiscal_period, statement_scope)
);

CREATE INDEX IF NOT EXISTS idx_periods_ticker ON periods(ticker, period_type, end_date);

CREATE TABLE IF NOT EXISTS financial_facts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    period_id   INTEGER NOT NULL REFERENCES periods(id) ON DELETE CASCADE,
    statement   TEXT NOT NULL,
    item        TEXT NOT NULL,
    value       REAL,
    unit        TEXT NOT NULL DEFAULT 'currency',
    is_derived  INTEGER NOT NULL DEFAULT 0,
    formula     TEXT,
    raw_label   TEXT,
    source      TEXT,
    UNIQUE (period_id, statement, item)
);

CREATE TABLE IF NOT EXISTS prices (
    ticker      TEXT NOT NULL,
    date        TEXT NOT NULL,
    open        REAL,
    high        REAL,
    low         REAL,
    close       REAL,
    adj_close   REAL,
    volume      REAL,
    source      TEXT NOT NULL,
    PRIMARY KEY (ticker, date)
);

CREATE TABLE IF NOT EXISTS macro_series (
    code        TEXT NOT NULL,
    date        TEXT NOT NULL,
    value       REAL NOT NULL,
    unit        TEXT,
    source      TEXT NOT NULL,
    source_url  TEXT,
    retrieved_at TEXT,
    priority    INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (code, date)
);

CREATE TABLE IF NOT EXISTS ingest_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    provider    TEXT NOT NULL,
    ticker      TEXT,
    dataset     TEXT,
    status      TEXT NOT NULL,
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    records     INTEGER DEFAULT 0,
    message     TEXT,
    issues_json TEXT
);

CREATE TABLE IF NOT EXISTS valuations (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker          TEXT NOT NULL,
    model           TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    currency        TEXT,
    assumptions_json TEXT NOT NULL,
    result_json     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS quotes (
    ticker       TEXT PRIMARY KEY,
    quote_json   TEXT NOT NULL,
    retrieved_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fx_rates (
    pair        TEXT NOT NULL,
    date        TEXT NOT NULL,
    rate        REAL NOT NULL,
    source      TEXT NOT NULL,
    retrieved_at TEXT,
    PRIMARY KEY (pair, date)
);
"""


def connect(path: str | Path | None = None) -> sqlite3.Connection:
    # FastAPI abre, usa y cierra la conexión de una petición en hilos distintos del pool
    # (nunca a la vez), así que se desactiva la verificación de hilo de sqlite3.
    conn = sqlite3.connect(str(path or DB_PATH), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db(path: str | Path | None = None) -> None:
    conn = connect(path)
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


@contextmanager
def session(path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

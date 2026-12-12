"""Routers de empresas y estados financieros."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query

from app.analytics import quality
from app.analytics.panel import load_panel
from app.analytics.statements import build_statement_table
from app.api.deps import get_conn, require_ticker
from app.domain.models import Company, DataQualityReport, StatementTable
from app.ingest.pipeline import data_freshness
from app.providers.base import utc_now
from app.storage import repository as repo
from app.valuation.service import market_snapshot_for

router = APIRouter(tags=["empresas"])


@router.get("/companies", response_model=list[Company])
def list_companies(conn: sqlite3.Connection = Depends(get_conn)) -> list[Company]:
    return [
        repo.build_company(row, repo.company_coverage(conn, row["ticker"]))
        for row in repo.get_company_rows(conn)
    ]


@router.get("/companies/{ticker}", response_model=Company)
def get_company(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> Company:
    resolved = require_ticker(ticker, conn)
    row = repo.get_company_row(conn, resolved)
    return repo.build_company(row, repo.company_coverage(conn, resolved))


@router.get("/companies/{ticker}/summary")
def company_summary(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    resolved = require_ticker(ticker, conn)
    row = repo.get_company_row(conn, resolved)
    company = repo.build_company(row, repo.company_coverage(conn, resolved))
    panel = load_panel(conn, resolved, "annual")
    q = quality.quality_report(conn, resolved)
    snapshot = None
    if not panel.is_empty() and not repo.load_prices(conn, resolved).empty:
        try:
            snapshot = market_snapshot_for(conn, resolved)
        except Exception:  # noqa: BLE001
            snapshot = None

    latest = None
    if not panel.is_empty():
        idx = len(panel.periods) - 1
        latest = {
            "fiscal_year": panel.periods[idx].fiscal_year,
            "end_date": panel.periods[idx].end_date.isoformat(),
            "currency": panel.currency,
            "revenue": panel.get("revenue", idx),
            "ebitda": panel.ebitda(idx)[0],
            "ebit": panel.get("ebit", idx),
            "net_income": panel.get("net_income_parent", idx) or panel.get("net_income", idx),
            "total_assets": panel.get("total_assets", idx),
            "net_debt": panel.get("net_debt", idx),
            # Solo para la etiqueta: la deuda neta incluye pasivos por arrendamientos cuando los hay.
            "net_debt_includes_leases": bool(panel.get("lease_liabilities", idx)),
            "equity": panel.get("equity_parent", idx),
        }

    return {
        "company": company.model_dump(mode="json"),
        "latest_period": latest,
        "market": snapshot.model_dump(mode="json") if snapshot else None,
        "quality": q.model_dump(mode="json"),
        "freshness": data_freshness(conn, resolved),
        "generated_at": utc_now(),
    }


@router.get("/companies/{ticker}/statements", response_model=StatementTable)
def get_statements(
    ticker: str,
    statement: str = Query("IS", pattern="^(IS|BS|CF)$"),
    period_type: str = Query("annual", pattern="^(annual|quarterly)$"),
    conn: sqlite3.Connection = Depends(get_conn),
) -> StatementTable:
    resolved = require_ticker(ticker, conn)
    try:
        table = build_statement_table(conn, resolved, statement, period_type)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not table.columns:
        raise HTTPException(
            status_code=404,
            detail=f"No hay períodos {period_type} cargados para {resolved}.",
        )
    return table


@router.get("/companies/{ticker}/quality", response_model=DataQualityReport)
def get_quality(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> DataQualityReport:
    resolved = require_ticker(ticker, conn)
    return quality.quality_report(conn, resolved)


@router.get("/companies/{ticker}/periods")
def get_periods(
    ticker: str,
    period_type: str = Query("annual", pattern="^(annual|quarterly)$"),
    conn: sqlite3.Connection = Depends(get_conn),
) -> list[dict]:
    resolved = require_ticker(ticker, conn)
    periods = repo.list_periods(conn, resolved, period_type)
    return [
        {
            "id": p.id, "fiscal_year": p.fiscal_year, "fiscal_period": p.fiscal_period,
            "end_date": p.end_date.isoformat(), "currency": p.currency,
            "source": p.source, "status": p.status.value,
            "retrieved_at": p.retrieved_at,
        }
        for p in periods
    ]

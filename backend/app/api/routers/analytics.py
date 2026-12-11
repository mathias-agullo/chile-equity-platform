"""Routers de indicadores, crecimiento y comparables."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.analytics import growth as growth_engine
from app.analytics.comparables import ComparablesResponse, build_comparison
from app.analytics.panel import load_panel
from app.analytics.ratios import compute_ratio_series, ratio_catalog
from app.api.deps import get_conn, require_ticker
from app.domain.catalog import resolve_ticker
from app.domain.models import CagrBlock, GrowthBlock, RatioSeries

router = APIRouter(tags=["indicadores"])


@router.get("/ratios/catalog")
def get_ratio_catalog() -> list[dict]:
    return ratio_catalog()


@router.get("/companies/{ticker}/ratios", response_model=list[RatioSeries])
def get_ratios(
    ticker: str,
    years: str | None = Query(None, description="Años separados por coma"),
    keys: str | None = Query(None, description="Indicadores separados por coma"),
    conn: sqlite3.Connection = Depends(get_conn),
) -> list[RatioSeries]:
    resolved = require_ticker(ticker, conn)
    panel = load_panel(conn, resolved, "annual")
    year_list = [int(y) for y in years.split(",")] if years else None
    key_list = [k.strip() for k in keys.split(",")] if keys else None
    return compute_ratio_series(panel, keys=key_list, years=year_list)


@router.get("/companies/{ticker}/growth")
def get_growth(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    resolved = require_ticker(ticker, conn)
    panel = load_panel(conn, resolved, "annual")
    return {
        "yearly": [g.model_dump(mode="json") for g in growth_engine.growth_blocks(panel)],
        "cagr": [c.model_dump(mode="json") for c in growth_engine.cagr_set(panel)],
    }


@router.get("/companies/{ticker}/comparables", response_model=ComparablesResponse)
def get_comparables(
    ticker: str,
    peers: str | None = Query(None, description="Tickers separados por coma"),
    conn: sqlite3.Connection = Depends(get_conn),
) -> ComparablesResponse:
    resolved = require_ticker(ticker, conn)
    peer_list = None
    if peers:
        peer_list = []
        for value in peers.split(","):
            candidate = resolve_ticker(value.strip())
            if candidate:
                peer_list.append(candidate)
    return build_comparison(conn, resolved, peer_list)

"""Router de análisis bursátil."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.analytics import market as market_analytics
from app.api.deps import get_conn, require_ticker
from app.storage import repository as repo
from app.valuation import service as valuation_service

router = APIRouter(tags=["mercado"])


@router.get("/companies/{ticker}/market")
def get_market(
    ticker: str,
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    resolved = require_ticker(ticker, conn)
    prices = repo.load_prices(conn, resolved)
    if prices.empty:
        return {
            "ticker": resolved, "available": False,
            "reason": "No hay precios cargados. Ejecute la ingesta de mercado.",
        }

    snapshot = valuation_service.market_snapshot_for(conn, resolved)
    bench = valuation_service.benchmark_series(conn, exclude=resolved)
    series = prices["adj_close"].dropna()
    tpm = repo.macro_latest(conn).get("tpm")
    rf = float(tpm["value"]) / 100.0 if tpm else None
    returns = market_analytics.return_table(series, risk_free=rf)
    beta_info = market_analytics.beta(series, bench) if not bench.empty else None
    multiples, inputs, notes = valuation_service.multiples_for(conn, resolved)

    return {
        "ticker": resolved,
        "available": True,
        "snapshot": snapshot.model_dump(mode="json"),
        "returns": [r.model_dump(mode="json") for r in returns],
        "beta": beta_info,
        "benchmark": {
            "name": str(bench.name or market_analytics.BENCHMARK_NAME),
            "is_official": str(bench.name).startswith("IPSA"),
            "note": "Cierres del IPSA cargados desde data/ipsa.csv." if str(bench.name).startswith("IPSA")
                    else "Yahoo no publica el IPSA; el benchmark es un índice propio equiponderado "
                         "con las empresas del catálogo, sin la empresa analizada.",
        },
        "multiples": [m.model_dump(mode="json") for m in multiples],
        "multiple_inputs": inputs,
        "notes": notes,
        "risk_free": rf,
    }


@router.get("/companies/{ticker}/prices")
def get_prices(
    ticker: str,
    start: str | None = Query(None, description="Fecha ISO YYYY-MM-DD"),
    limit: int = Query(3000, ge=10, le=10000),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    resolved = require_ticker(ticker, conn)
    frame = repo.load_prices(conn, resolved, start=start)
    if frame.empty:
        return {"ticker": resolved, "points": [], "available": False}
    frame = frame.tail(limit)
    return {
        "ticker": resolved,
        "available": True,
        "points": [
            {
                "date": idx.date().isoformat(),
                "close": _f(row.get("close")),
                "adj_close": _f(row.get("adj_close")),
                "volume": _f(row.get("volume")),
            }
            for idx, row in frame.iterrows()
        ],
    }


@router.get("/market/benchmark")
def get_benchmark(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    index = valuation_service.benchmark_series(conn)
    if index.empty:
        return {"available": False, "points": []}
    return {
        "available": True,
        "name": market_analytics.BENCHMARK_NAME,
        "is_official": False,
        "points": [
            {"date": idx.date().isoformat(), "level": float(value)}
            for idx, value in index.tail(3000).items()
        ],
    }


def _f(value) -> float | None:
    try:
        import math

        if value is None or (isinstance(value, float) and math.isnan(value)):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None

"""Router de administración de datos (ingesta y monitoreo).

No hay autenticación en el MVP: la API está pensada para ejecutarse en local.
Antes de exponerla en una red se debe añadir autenticación.
"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_conn
from app.domain.catalog import resolve_ticker
from app.ingest import pipeline
from app.storage import repository as repo

router = APIRouter(tags=["administración"], prefix="/admin")


class IngestRequest(BaseModel):
    tickers: list[str] = []
    prices: bool = True
    quarterly: bool = True
    macro: bool = False


@router.post("/ingest")
def ingest(payload: IngestRequest, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    results: dict = {"companies": [], "macro": None, "errors": []}
    if payload.macro:
        results["macro"] = pipeline.ingest_macro(conn)

    targets = payload.tickers or []
    resolved: list[str] = []
    for value in targets:
        ticker = resolve_ticker(value)
        if not ticker:
            results["errors"].append(f"Ticker no reconocido: {value}")
            continue
        resolved.append(ticker)

    for ticker in resolved:
        results["companies"].append(
            pipeline.ingest_company(conn, ticker, prices=payload.prices,
                                    quarterly=payload.quarterly)
        )
    return results


@router.post("/macro/refresh")
def refresh_macro(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    return pipeline.ingest_macro(conn)


@router.get("/ingests")
def ingests(limit: int = 50, conn: sqlite3.Connection = Depends(get_conn)) -> list[dict]:
    if limit < 1 or limit > 500:
        raise HTTPException(status_code=422, detail="limit fuera de rango (1-500).")
    return repo.recent_ingests(conn, limit)


@router.get("/coverage")
def coverage(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict]:
    out = []
    for row in repo.get_company_rows(conn):
        item = dict(row)
        item.pop("notes_json", None)
        item.update(repo.company_coverage(conn, row["ticker"]))
        out.append(item)
    return out

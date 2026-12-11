"""Servicios de dependencias para la API."""

from __future__ import annotations

import sqlite3
from typing import Iterator

from fastapi import HTTPException

from app.domain.catalog import resolve_ticker
from app.storage import db, repository as repo


def get_conn() -> Iterator[sqlite3.Connection]:
    with db.session() as conn:  # confirma al terminar; deshace si hay error
        yield conn


def require_ticker(value: str, conn: sqlite3.Connection) -> str:
    ticker = resolve_ticker(value)
    if not ticker:
        raise HTTPException(status_code=404, detail=f"Empresa no encontrada: {value}")
    if repo.get_company_row(conn, ticker) is None:
        raise HTTPException(
            status_code=404,
            detail="La empresa existe en el catálogo pero no está cargada en la base de datos.",
        )
    return ticker

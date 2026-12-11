"""Punto de entrada de la API.

Ejecutar en desarrollo::

    uvicorn app.main:app --reload --port 8000

La documentación interactiva queda en ``/docs`` y el esquema en ``/openapi.json``.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routers import admin, analytics, companies, macro, market, meta, reports, valuation
from app.core.config import FRONTEND_ORIGINS
from app.ingest.pipeline import seed_catalog
from app.storage import db


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    with db.session() as conn:
        seed_catalog(conn)
    yield


app = FastAPI(
    title="Plataforma de Análisis Financiero — Empresas Chilenas",
    description=(
        "Análisis financiero, indicadores, mercado, valorización DCF y comparables de "
        "emisores chilenos. Todos los cálculos son determinísticos y trazables; la IA "
        "es un módulo opcional no requerido."
    ),
    version="0.4.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for module in (meta, companies, analytics, market, valuation, macro, reports, admin):
    app.include_router(module.router, prefix="/api")


@app.get("/")
def root() -> dict:
    return {
        "name": "Chile Equity Platform API",
        "version": app.version,
        "docs": "/docs",
        "api": "/api",
    }

"""Router de metadatos, estado del sistema y fuentes."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import get_conn
from app.core import cache
from app.core.config import DB_PATH, DEFAULT_CORPORATE_TAX_RATE
from app.domain.catalog import COMPANIES
from app.providers.base import utc_now
from app.providers.bcch import BCChProvider
from app.providers.cmf import CMFProvider
from app.providers.manual import ManualStatementProvider
from app.providers.macro_mindicador import MindicadorProvider
from app.providers.yahoo import YahooFinanceProvider
from app.storage import repository as repo

router = APIRouter(tags=["sistema"])


def _provider_statuses() -> list[dict]:
    def collect() -> list[dict]:
        providers = [BCChProvider(), CMFProvider(), YahooFinanceProvider(),
                     MindicadorProvider(), ManualStatementProvider()]
        return [p.status().__dict__ for p in providers]

    return cache.get_or_set("provider_status", collect, ttl_seconds=600)


@router.get("/health")
def health(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    counts = {}
    for table in ("companies", "periods", "financial_facts", "prices", "macro_series"):
        row = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()
        counts[table] = int(row["n"]) if row else 0
    return {
        "status": "ok",
        "time": utc_now(),
        "database": str(DB_PATH),
        "counts": counts,
        "default_tax_rate": DEFAULT_CORPORATE_TAX_RATE,
    }


@router.get("/meta/sources")
def sources() -> dict:
    return {
        "generated_at": utc_now(),
        "providers": _provider_statuses(),
        "hierarchy": [
            "CMF — fuente oficial de estados financieros y hechos esenciales "
            "(requiere API key para su API; EEFF vía importación manual controlada).",
            "Banco Central de Chile (SI3) — fuente oficial macro (requiere credenciales).",
            "Bolsa de Santiago — información bursátil oficial (portal con protección "
            "anti-bot; no se implementó conector no oficial).",
            "Yahoo Finance — fuente complementaria de mercado y respaldo de EEFF.",
            "mindicador.cl — agregador público de indicadores (fuente secundaria).",
        ],
    }


@router.get("/meta/datasets")
def datasets(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict]:
    rows = repo.recent_ingests(conn, 200)
    summary: dict[tuple, dict] = {}
    for row in rows:
        key = (row["dataset"], row["provider"])
        node = summary.setdefault(key, {
            "dataset": row["dataset"], "provider": row["provider"],
            "runs": 0, "last_status": None, "last_run": None, "records": 0,
        })
        node["runs"] += 1
        if not node["last_run"] or row["finished_at"] > node["last_run"]:
            node["last_run"] = row["finished_at"]
            node["last_status"] = row["status"]
            node["records"] = row["records"]
    return sorted(summary.values(), key=lambda x: x["dataset"])


@router.get("/meta/methodology")
def methodology() -> dict:
    return {
        "percentages": "Los indicadores en % se expresan en puntos porcentuales (15.2 = 15,2%).",
        "averaging": "Los ratios de balance usan el promedio entre el saldo inicial y final "
                     "cuando existe el período anterior; si no, el saldo de cierre con "
                     "calidad 'medium'.",
        "ebitda": "EBITDA canónico = EBIT + D&A. El EBITDA reportado por el proveedor se "
                  "conserva y se compara, pero no se usa si diverge.",
        "missing_data": "Un dato ausente nunca se reemplaza por cero; se marca como no "
                        "disponible con el motivo.",
        "valuation": "DCF de FCFF con WACC. Bancos e instituciones financieras quedan "
                     "excluidos del DCF hasta implementar DDM/Excess Return.",
        "terminal_value": "Valor terminal por Gordon: FCFF_(n+1) / (WACC − g), con WACC > g "
                          "obligatorio. Alternativa por múltiplo de salida disponible.",
        "scenarios": "Pesimista/Base/Optimista modifican crecimiento, margen, WACC y g en "
                     "puntos fijos; no son probabilidades.",
        "comparables": "Solo se comparan indicadores adimensionales entre industrias; los "
                       "montos quedan en la moneda de reporte de cada empresa.",
        "banks": "Para bancos, liquidez corriente, rotación y EV/EBITDA no son aplicables.",
        "sources": "Cada dato conserva fuente, fecha de extracción, moneda y período.",
    }


@router.get("/meta/companies/catalog")
def catalog() -> list[dict]:
    return [
        {
            "ticker": c.ticker, "name": c.name, "legal_name": c.legal_name,
            "sector": c.sector, "industry": c.industry, "industry_group": c.industry_group,
            "reporting_currency": c.reporting_currency, "is_financial": c.is_financial,
            "rut": c.rut, "rut_verified": c.rut_verified,
        }
        for c in COMPANIES
    ]

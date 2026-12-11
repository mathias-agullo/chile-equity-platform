"""Router macroeconómico."""

from __future__ import annotations

import sqlite3
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import get_conn
from app.providers.bcch import SERIES as BCCH_SERIES
from app.providers.macro_mindicador import SERIES as MINDICADOR_SERIES
from app.providers.base import utc_now
from app.storage import repository as repo

router = APIRouter(tags=["macro"])

LABELS = {
    "tpm": {"label": "Tasa de Política Monetaria", "unit": "%", "official": True},
    "uf": {"label": "Unidad de Fomento", "unit": "CLP", "official": True},
    "dolar": {"label": "Dólar observado", "unit": "CLP/USD", "official": True},
    "ipc": {"label": "IPC (variación mensual)", "unit": "%", "official": True},
    "imacec": {"label": "IMACEC", "unit": "índice", "official": True},
    "libra_cobre": {"label": "Libra de cobre", "unit": "USD/lb", "official": False},
    "tasa_desempleo": {"label": "Tasa de desempleo", "unit": "%", "official": False},
    "utm": {"label": "Unidad Tributaria Mensual", "unit": "CLP", "official": True},
    "euro": {"label": "Euro", "unit": "CLP/EUR", "official": True},
}

# Frecuencia esperada para detectar series desactualizadas.
STALE_DAYS = {"tpm": 7, "uf": 7, "dolar": 5, "ipc": 45, "imacec": 60,
              "libra_cobre": 7, "tasa_desempleo": 60, "utm": 35, "euro": 7}


@router.get("/macro/summary")
def macro_summary(conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    latest = repo.macro_latest(conn)
    out = []
    for code, meta in LABELS.items():
        node = latest.get(code)
        if not node:
            out.append({**meta, "code": code, "value": None, "date": None,
                        "source": None, "stale": True, "status": "no_disponible"})
            continue
        try:
            age = (date.today() - date.fromisoformat(str(node["date"])[:10])).days
        except ValueError:
            age = None
        threshold = STALE_DAYS.get(code, 30)
        out.append({
            **meta, "code": code, "value": node["value"], "date": str(node["date"])[:10],
            "source": node["source"], "age_days": age,
            "stale": age is None or age > threshold,
            "status": "ok" if age is not None and age <= threshold else "desactualizado",
        })
    return {
        "generated_at": utc_now(),
        "series": out,
        "source_note": (
            "Valores provenientes de la fuente indicada en cada serie. Cuando la fuente "
            "es mindicador.cl se trata de un agregador no oficial que replica datos del "
            "Banco Central de Chile e INE."
        ),
    }


@router.get("/macro/series/{code}")
def macro_series(
    code: str,
    start: str | None = Query(None, description="YYYY-MM-DD"),
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    if code not in LABELS:
        raise HTTPException(status_code=404, detail=f"Serie no soportada: {code}")
    frame = repo.load_macro(conn, code, start=start)
    if frame.empty:
        return {"code": code, "available": False, "points": [], **LABELS[code]}
    return {
        "code": code, **LABELS[code], "available": True,
        "points": [
            {"date": idx.date().isoformat(), "value": float(row["value"])}
            for idx, row in frame.iterrows()
        ],
        "source": frame["source"].iloc[-1],
    }


@router.get("/macro/catalog")
def macro_catalog(conn: sqlite3.Connection = Depends(get_conn)) -> list[dict]:
    latest = repo.macro_latest(conn)
    rows = []
    for code, meta in LABELS.items():
        node = latest.get(code)
        rows.append({
            "code": code, "label": meta["label"], "unit": meta["unit"],
            "official_primary": meta["official"],
            "available": node is not None,
            "source": node["source"] if node else None,
            "last_observation": str(node["date"])[:10] if node else None,
            "points_available": _count(conn, code),
        })
    return rows


@router.get("/macro/context/{ticker}")
def macro_context(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    """Relaciones sugeridas entre macro y empresa, sin afirmar causalidad."""
    from app.api.deps import require_ticker
    from app.domain.catalog import BY_TICKER

    resolved = require_ticker(ticker, conn)
    seed = BY_TICKER.get(resolved)
    if not seed:
        raise HTTPException(status_code=404, detail="Empresa sin metadatos.")
    latest = repo.macro_latest(conn)

    relevant: list[dict] = []
    group = seed.industry_group.lower()
    industry = seed.industry.lower()

    def add(code: str, channel: str, note: str) -> None:
        node = latest.get(code)
        relevant.append({
            "code": code, "label": LABELS[code]["label"], "unit": LABELS[code]["unit"],
            "value": node["value"] if node else None,
            "date": str(node["date"])[:10] if node else None,
            "channel": channel, "note": note,
        })

    if "banco" in group:
        add("tpm", "Margen financiero", "La TPM influye en el costo de funding y en el spread de colocaciones.")
        add("ipc", "Indexación", "La inflación afecta la reajustabilidad de activos y pasivos.")
    if "retail" in group or "consumo" in seed.sector.lower():
        add("imacec", "Demanda interna", "La actividad económica se asocia al volumen de ventas minoristas.")
        add("tasa_desempleo", "Consumo de hogares", "El empleo incide en la capacidad de gasto de los hogares.")
        add("dolar", "Costos y conversión", "Afecta costos de importación y la traducción de filiales extranjeras.")
    if "material" in group or "miner" in industry:
        add("libra_cobre", "Precio de commodity", "Referencia para empresas mineras y de metales.")
        add("dolar", "Precio en CLP", "Los commodities se transan en USD; el tipo de cambio afecta ingresos en CLP.")
    if "utility" in group or "eléctric" in industry:
        add("tpm", "Costo de capital", "Las utilities intensivas en capital son sensibles a la tasa de descuento.")
        add("ipc", "Tarifas indexadas", "Parte de las tarifas reguladas se indexa a inflación.")
    if "energ" in group:
        add("dolar", "Precio de combustibles", "El crudo y los combustibles se transan en USD.")
        add("imacec", "Demanda de combustibles", "La actividad económica se relaciona con el consumo de combustibles.")
    if "transport" in group:
        add("dolar", "Costo de combustible", "El combustible de aviación se cotiza en USD.")
        add("imacec", "Demanda por viajes", "La actividad económica afecta el tráfico de pasajeros.")
    if "bebida" in group:
        add("imacec", "Consumo", "El volumen de bebidas sigue al consumo de los hogares.")
        add("ipc", "Precios y márgenes", "La inflación de costos presiona márgenes si no se traspasa a precios.")

    return {
        "ticker": resolved,
        "industry_group": seed.industry_group,
        "indicators": relevant,
        "caveat": (
            "Estas son relaciones económicas plausibles, no resultados de causalidad. "
            "La plataforma no estima elasticidades ni atribuye variaciones sin un modelo "
            "econométrico explícito."
        ),
    }


def _count(conn: sqlite3.Connection, code: str) -> int:
    row = conn.execute("SELECT COUNT(*) AS n FROM macro_series WHERE code=?", (code,)).fetchone()
    return int(row["n"]) if row else 0

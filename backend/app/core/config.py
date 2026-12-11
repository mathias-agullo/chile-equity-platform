"""Configuración global de la plataforma.

Todo lo configurable se resuelve por variables de entorno con valores por
defecto seguros para desarrollo local (SQLite + caché en disco).
"""

from __future__ import annotations

import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent

DATA_DIR = Path(os.getenv("CFP_DATA_DIR") or (PROJECT_ROOT / "data"))
DB_PATH = Path(os.getenv("CFP_DB_PATH") or (DATA_DIR / "platform.db"))
RAW_DIR = DATA_DIR / "raw"
CACHE_DIR = DATA_DIR / "cache"

for _p in (DATA_DIR, RAW_DIR, CACHE_DIR):
    _p.mkdir(parents=True, exist_ok=True)

API_HOST = os.getenv("CFP_HOST", "127.0.0.1")
API_PORT = int(os.getenv("CFP_PORT", "8000"))
FRONTEND_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CFP_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if o.strip()
]

# --- Credenciales de fuentes oficiales (opcionales) -------------------------
# CMF: la API pública exige una clave registrada en https://api.cmfchile.cl
CMF_API_KEY = os.getenv("CMF_API_KEY", "").strip()
CMF_API_BASE = os.getenv("CMF_API_BASE", "https://api.cmfchile.cl/api-sbifv3")

# Banco Central de Chile (SI3): requiere usuario y contraseña del portal.
BCCH_USER = os.getenv("BCCH_USER", "").strip()
BCCH_PASSWORD = os.getenv("BCCH_PASSWORD", "").strip()

# Yahoo Finance no requiere credenciales; se usa como fuente de mercado
# complementaria, nunca como sustituto de la CMF para estados financieros.
YAHOO_DELAY_SECONDS = float(os.getenv("CFP_YAHOO_DELAY", "0.45"))

# Tasa de impuesto corporativa de referencia en Chile (primera categoría).
# Se usa SOLO como valor por defecto editable; el usuario debe confirmarla.
DEFAULT_CORPORATE_TAX_RATE = float(os.getenv("CFP_DEFAULT_TAX", "27.0")) / 100.0

# Horizonte de proyección explícita del DCF (años).
DEFAULT_DCF_HORIZON = int(os.getenv("CFP_DCF_HORIZON", "5"))

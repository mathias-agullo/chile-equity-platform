"""Proveedor CMF (Comisión para el Mercado Financiero).

Situación verificada al construir la plataforma (ver ``docs/FUENTES.md``):

* ``api.cmfchile.cl`` responde y exige una **API key** registrada. Sin clave
  válida devuelve HTTP 500. Con clave, expone indicadores económicos
  (``/recursos_api/{serie}``) en JSON/XML.
* El portal de estados financieros (``www.cmfchile.cl``) publica XBRL/Excel/PDF
  por entidad, pero **no** ofrece descarga masiva sin sesión y bloquea
  peticiones automatizadas. Por eso los EEFF de la CMF se incorporan mediante
  importación manual controlada (``providers/manual.py``) y no mediante un
  conector ficticio.

Este módulo implementa solo lo que se puede verificar. Si falta la clave, el
proveedor se declara no disponible.
"""

from __future__ import annotations

import re
from typing import Any

import httpx

from app.core.config import CMF_API_BASE, CMF_API_KEY
from app.providers.base import MacroPoint, ProviderError, ProviderStatus

SERIES = {
    "uf": {"label": "Unidad de Fomento", "unit": "CLP", "path": "uf"},
    "dolar": {"label": "Dólar observado", "unit": "CLP/USD", "path": "dolar"},
    "euro": {"label": "Euro", "unit": "CLP/EUR", "path": "euro"},
    "ipc": {"label": "IPC", "unit": "%", "path": "ipc"},
    "utm": {"label": "Unidad Tributaria Mensual", "unit": "CLP", "path": "utm"},
    "tpm": {"label": "Tasa de Política Monetaria", "unit": "%", "path": "tpm"},
}


class CMFProvider:
    name = "cmf"
    label = "Comisión para el Mercado Financiero"
    kind = "official"
    docs_url = "https://api.cmfchile.cl"

    def __init__(self, api_key: str | None = None, timeout: float = 20.0):
        self._api_key = (api_key if api_key is not None else CMF_API_KEY).strip()
        self._timeout = timeout

    def status(self) -> ProviderStatus:
        if not self._api_key:
            return ProviderStatus(
                name=self.name, label=self.label, available=False, kind=self.kind,
                requires_credentials=True,
                reason=(
                    "Falta CMF_API_KEY. La API de la CMF exige una clave registrada "
                    "en api.cmfchile.cl; sin ella no se pueden consultar series."
                ),
                docs_url=self.docs_url,
            )
        try:
            r = httpx.get(
                f"{CMF_API_BASE}/recursos_api/uf",
                params={"apikey": self._api_key, "formato": "json"},
                timeout=self._timeout,
            )
            ok = r.status_code == 200
            return ProviderStatus(
                name=self.name, label=self.label, available=ok, kind=self.kind,
                requires_credentials=True,
                reason=None if ok else f"HTTP {r.status_code}: clave inválida o servicio no disponible.",
                docs_url=self.docs_url,
            )
        except Exception as exc:  # noqa: BLE001
            return ProviderStatus(
                name=self.name, label=self.label, available=False, kind=self.kind,
                requires_credentials=True, reason=f"Error de conexión: {exc}",
                docs_url=self.docs_url,
            )

    def fetch_series(self, code: str, start: str | None = None) -> list[MacroPoint]:
        if not self._api_key:
            raise ProviderError(self.name, "Falta CMF_API_KEY.", retryable=False)
        if code not in SERIES:
            raise ProviderError(self.name, f"Serie no soportada: {code}", retryable=False)

        url = f"{CMF_API_BASE}/recursos_api/{SERIES[code]['path']}"
        if start:
            url = f"{url}/{start[:7]}"
        try:
            r = httpx.get(url, params={"apikey": self._api_key, "formato": "json"}, timeout=self._timeout)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(self.name, f"Error de red: {exc}") from exc
        if r.status_code != 200:
            raise ProviderError(self.name, f"HTTP {r.status_code} al consultar {code}")

        try:
            payload: Any = r.json()
        except ValueError as exc:
            raise ProviderError(self.name, "Respuesta no JSON de la CMF.") from exc

        rows = self._extract_rows(payload)
        points: list[MacroPoint] = []
        for row in rows:
            fecha = row.get("Fecha") or row.get("fecha")
            valor = row.get("Valor") or row.get("valor")
            if fecha is None or valor is None:
                continue
            cleaned = re.sub(r"[^\d,.\-]", "", str(valor)).replace(".", "").replace(",", ".")
            try:
                value = float(cleaned)
            except ValueError:
                continue
            points.append(
                MacroPoint(
                    code=code,
                    date=str(fecha)[:10],
                    value=value,
                    unit=SERIES[code]["unit"],
                    source=self.name,
                    source_url=url,
                )
            )
        if not points:
            raise ProviderError(self.name, f"Serie {code} sin observaciones utilizables.")
        return points

    @staticmethod
    def _extract_rows(payload: Any) -> list[dict]:
        if isinstance(payload, list):
            return [r for r in payload if isinstance(r, dict)]
        if isinstance(payload, dict):
            for value in payload.values():
                if isinstance(value, list):
                    return [r for r in value if isinstance(r, dict)]
        return []

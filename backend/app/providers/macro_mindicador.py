"""Proveedor macroeconómico vía mindicador.cl.

``mindicador.cl`` es un agregador público **no oficial**. Sus series se
construyen a partir de información del Banco Central de Chile e INE, pero la
plataforma no puede garantizar equivalencia exacta. Por eso cada punto se
almacena con ``source="mindicador.cl"`` y se presenta al usuario como fuente
secundaria; el proveedor oficial (BCCh SI3) está disponible si se configuran
credenciales.

Se eligió por confiabilidad operativa: no requiere credenciales y publica
series históricas por año. No se inventan valores: si una serie no existe, se
levanta ``ProviderError``.
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx

from app.providers.base import MacroPoint, ProviderError, ProviderStatus

BASE = "https://mindicador.cl/api"

# Códigos expuestos por el agregador -> metadatos de la plataforma.
SERIES: dict[str, dict[str, str]] = {
    "tpm": {"label": "Tasa de Política Monetaria", "unit": "%", "freq": "diaria"},
    "uf": {"label": "Unidad de Fomento", "unit": "CLP", "freq": "diaria"},
    "dolar": {"label": "Dólar observado", "unit": "CLP/USD", "freq": "diaria"},
    "euro": {"label": "Euro", "unit": "CLP/EUR", "freq": "diaria"},
    "ipc": {"label": "IPC (variación mensual)", "unit": "%", "freq": "mensual"},
    "imacec": {"label": "IMACEC (variación anual)", "unit": "%", "freq": "mensual"},
    "libra_cobre": {"label": "Libra de cobre", "unit": "USD/lb", "freq": "diaria"},
    "tasa_desempleo": {"label": "Tasa de desempleo", "unit": "%", "freq": "mensual"},
    "utm": {"label": "Unidad Tributaria Mensual", "unit": "CLP", "freq": "mensual"},
}


class MindicadorProvider:
    name = "mindicador"
    label = "mindicador.cl (agregador; fuente primaria BCCh/INE)"
    kind = "aggregator"
    docs_url = "https://mindicador.cl"

    def __init__(self, timeout: float = 20.0):
        self._timeout = timeout

    def status(self) -> ProviderStatus:
        try:
            r = httpx.get(f"{BASE}/dolar", timeout=self._timeout)
            ok = r.status_code == 200
            return ProviderStatus(
                name=self.name, label=self.label, available=ok, kind=self.kind,
                requires_credentials=False,
                reason=None if ok else f"HTTP {r.status_code}", docs_url=self.docs_url,
            )
        except Exception as exc:  # noqa: BLE001
            return ProviderStatus(
                name=self.name, label=self.label, available=False, kind=self.kind,
                reason=f"Error de conexión: {exc}", docs_url=self.docs_url,
            )

    def fetch_series(self, code: str, start: str | None = None) -> list[MacroPoint]:
        if code not in SERIES:
            raise ProviderError(self.name, f"Serie no soportada: {code}", retryable=False)

        raw: list[dict] = []
        if start:
            try:
                year = int(start[:4])
            except ValueError as exc:
                raise ProviderError(self.name, f"Fecha inicial inválida: {start}", retryable=False) from exc
            current_year = datetime.now(timezone.utc).year
            for y in range(year, current_year + 1):
                raw.extend(self._get_year(code, y))
        else:
            raw = self._get_year(code, None)

        points: list[MacroPoint] = []
        for row in raw:
            try:
                value = float(row["valor"])
                day = datetime.fromisoformat(row["fecha"].replace("Z", "+00:00")).date().isoformat()
            except (KeyError, TypeError, ValueError):
                continue
            points.append(
                MacroPoint(
                    code=code,
                    date=day,
                    value=value,
                    unit=SERIES[code]["unit"],
                    source=self.name,
                    source_url=f"{BASE}/{code}",
                )
            )
        if not points:
            raise ProviderError(self.name, f"La serie {code} no devolvió observaciones.")
        points.sort(key=lambda p: p.date)
        return points

    def _get_year(self, code: str, year: int | None) -> list[dict]:
        url = f"{BASE}/{code}" if year is None else f"{BASE}/{code}/{year}"
        try:
            r = httpx.get(url, timeout=self._timeout)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(self.name, f"Error de red en {url}: {exc}") from exc
        if r.status_code != 200:
            raise ProviderError(self.name, f"HTTP {r.status_code} en {url}")
        payload = r.json()
        return payload.get("serie", []) if isinstance(payload, dict) else []

    def fetch_snapshot(self) -> dict[str, dict]:
        """Último valor de cada serie disponible (para el resumen macro)."""
        try:
            r = httpx.get(BASE, timeout=self._timeout)
            r.raise_for_status()
            payload = r.json()
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(self.name, f"No se pudo obtener el resumen macro: {exc}") from exc

        out: dict[str, dict] = {}
        for code, meta in SERIES.items():
            node = payload.get(code)
            if not isinstance(node, dict) or "valor" not in node:
                continue
            out[code] = {
                "code": code,
                "label": meta["label"],
                "unit": meta["unit"],
                "value": float(node["valor"]),
                "date": str(node.get("fecha", ""))[:10],
                "source": self.name,
                "source_url": BASE,
                "official": False,
            }
        return out

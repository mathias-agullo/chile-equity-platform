"""Proveedor oficial del Banco Central de Chile (SI3).

Requiere usuario y contraseña del portal SI3 (registro gratuito). Sin
credenciales el proveedor queda **no disponible** y la plataforma usa el
agregador como respaldo, informándolo en la interfaz.

Este módulo no simula datos: si la librería no está instalada, faltan
credenciales o el cuadro no existe, levanta ``ProviderError``.
"""

from __future__ import annotations

from typing import Any

from app.core.config import BCCH_PASSWORD, BCCH_USER
from app.providers.base import MacroPoint, ProviderError, ProviderStatus, utc_now

# Identificadores de series del Catálogo Electrónico del BCCh.
# Documentados en https://si3.bcentral.cl/Siete/ES/Siete/Cuadro
SERIES: dict[str, dict[str, str]] = {
    "tpm": {
        "label": "Tasa de Política Monetaria",
        "unit": "%",
        "series_id": "F022.TPM.TIN.D001.NO.Z.D",
    },
    "uf": {"label": "Unidad de Fomento", "unit": "CLP", "series_id": "F073.UFF.PRE.Z.D"},
    "dolar": {"label": "Dólar observado", "unit": "CLP/USD", "series_id": "F073.TCO.PRE.Z.D"},
    "ipc": {"label": "IPC (variación mensual)", "unit": "%", "series_id": "F074.IPC.VAR.Z.Z.C.M"},
    "imacec": {
        "label": "IMACEC (índice)",
        "unit": "índice",
        "series_id": "F032.IMC.IND.Z.Z.EP18.Z.Z.0.M",
    },
}


class BCChProvider:
    name = "bcch_si3"
    label = "Banco Central de Chile (SI3)"
    kind = "official"
    docs_url = "https://si3.bcentral.cl"

    def status(self) -> ProviderStatus:
        if not (BCCH_USER and BCCH_PASSWORD):
            return ProviderStatus(
                name=self.name,
                label=self.label,
                available=False,
                kind=self.kind,
                requires_credentials=True,
                reason="Faltan credenciales BCCH_USER / BCCH_PASSWORD.",
                docs_url=self.docs_url,
            )
        try:
            import bcchapi  # noqa: F401
        except ImportError:
            return ProviderStatus(
                name=self.name, label=self.label, available=False, kind=self.kind,
                requires_credentials=True, reason="Librería bcchapi no instalada.",
                docs_url=self.docs_url,
            )
        return ProviderStatus(
            name=self.name, label=self.label, available=True, kind=self.kind,
            requires_credentials=True,
            reason="Credenciales configuradas (no se valida sesión hasta la primera consulta).",
            docs_url=self.docs_url,
        )

    def fetch_series(self, code: str, start: str | None = None) -> list[MacroPoint]:
        if not (BCCH_USER and BCCH_PASSWORD):
            raise ProviderError(
                self.name, "Faltan credenciales del Banco Central (BCCH_USER/BCCH_PASSWORD).",
                retryable=False,
            )
        if code not in SERIES:
            raise ProviderError(self.name, f"Serie no soportada: {code}", retryable=False)

        try:
            from bcchapi import Siete
        except ImportError as exc:  # pragma: no cover
            raise ProviderError(self.name, "Librería bcchapi no instalada.", retryable=False) from exc

        since = start or "2010-01-01"
        until = utc_now()[:10]
        try:
            client = Siete(BCCH_USER, BCCH_PASSWORD)
            frame: Any = client.cuadro(
                series=[SERIES[code]["series_id"]],
                nombres=[code],
                desde=since,
                hasta=until,
            )
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(self.name, f"Error consultando SI3: {exc}") from exc

        points: list[MacroPoint] = []
        if frame is None or len(frame) == 0:
            raise ProviderError(self.name, f"La serie {code} no devolvió observaciones.")
        for index, row in frame.iterrows():
            value = row.get(code)
            if value is None:
                continue
            try:
                value = float(str(value).replace(",", "."))
            except ValueError:
                continue
            day = str(index)[:10]
            points.append(
                MacroPoint(
                    code=code,
                    date=day,
                    value=value,
                    unit=SERIES[code]["unit"],
                    source=self.name,
                    source_url=self.docs_url,
                )
            )
        if not points:
            raise ProviderError(self.name, f"Serie {code} vacía tras normalización.")
        return points

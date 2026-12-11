"""Importación manual controlada de estados financieros (CMF u otra fuente).

La CMF no permite descarga masiva automatizada de EEFF. El flujo soportado es:

1. El analista descarga el estado financiero desde el portal de la CMF
   (XBRL / Excel / PDF) o desde la memoria anual.
2. Lo transcribe a la plantilla ``docs/plantillas/eeff_manual.csv``.
3. Lo importa con ``python -m app.ingest.cli import --file ruta.csv``.

La importación valida cada partida contra el catálogo canónico y **rechaza**
etiquetas desconocidas en lugar de adivinar. Cada fila exige fuente y moneda.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from app.domain.catalog import resolve_ticker
from app.domain.enums import Statement
from app.domain.items import ITEMS_BY_KEY
from app.providers.base import ProviderError, ProviderStatus

REQUIRED_COLUMNS = {
    "ticker",
    "period_end",
    "fiscal_year",
    "fiscal_period",
    "statement",
    "item",
    "value",
    "currency",
    "source",
}


NUMBER = re.compile(r"-?\d+([.,]\d+)?")
AMBIGUOUS = re.compile(r"-?[1-9]\d{0,2}[.,]\d{3}")


@dataclass
class ManualImportResult:
    rows: list[dict]
    errors: list[str]

    @property
    def ok(self) -> bool:
        return not self.errors


class ManualStatementProvider:
    name = "manual_import"
    label = "Importación manual (CMF / memoria anual)"
    kind = "manual"
    docs_url = "docs/plantillas/eeff_manual.csv"

    def status(self) -> ProviderStatus:
        return ProviderStatus(
            name=self.name,
            label=self.label,
            available=True,
            kind=self.kind,
            requires_credentials=False,
            reason="Disponible: requiere un archivo con el formato de la plantilla.",
            docs_url=self.docs_url,
        )

    def parse_csv(self, path: str | Path) -> ManualImportResult:
        path = Path(path)
        if not path.exists():
            raise ProviderError(self.name, f"No existe el archivo {path}", retryable=False)

        errors: list[str] = []
        rows: list[dict] = []
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
            if missing:
                raise ProviderError(
                    self.name,
                    f"Faltan columnas obligatorias: {sorted(missing)}",
                    retryable=False,
                )
            for n, row in enumerate(reader, start=2):
                statement = (row.get("statement") or "").strip().upper()
                item = (row.get("item") or "").strip()
                if statement not in {s.value for s in Statement}:
                    errors.append(f"Línea {n}: statement inválido '{statement}'.")
                    continue
                item_def = ITEMS_BY_KEY.get(item)
                if item_def is None:
                    errors.append(f"Línea {n}: partida desconocida '{item}'.")
                    continue
                if item_def.statement != statement:
                    errors.append(
                        f"Línea {n}: '{item}' pertenece a {item_def.statement}, no a {statement}."
                    )
                    continue
                text = (row.get("value") or "").strip()
                # "1.234" puede ser mil doscientos o uno coma dos: se rechaza.
                if AMBIGUOUS.fullmatch(text) or not NUMBER.fullmatch(text):
                    errors.append(
                        f"Línea {n}: valor '{text}' no válido. Escriba sin separador de miles "
                        "(1234567 o 1234,5).")
                    continue
                value = float(text.replace(",", "."))
                ticker = resolve_ticker((row.get("ticker") or "").strip())
                if not ticker:
                    errors.append(f"Línea {n}: ticker desconocido '{row.get('ticker')}'.")
                    continue
                try:
                    fiscal_year = int(row.get("fiscal_year") or "")
                    date.fromisoformat((row.get("period_end") or "").strip())
                except ValueError:
                    errors.append(f"Línea {n}: fiscal_year o period_end (AAAA-MM-DD) inválido.")
                    continue
                currency = (row.get("currency") or "").strip().upper()
                if currency not in {"CLP", "USD", "EUR"}:
                    errors.append(f"Línea {n}: moneda inválida '{currency}'.")
                    continue
                if not (row.get("source") or "").strip():
                    errors.append(f"Línea {n}: la fuente es obligatoria.")
                    continue
                rows.append(
                    {
                        "ticker": ticker,
                        "period_end": (row.get("period_end") or "").strip(),
                        "fiscal_year": fiscal_year,
                        "fiscal_period": (row.get("fiscal_period") or "FY").strip().upper(),
                        "statement": statement,
                        "item": item,
                        "value": value,
                        "currency": currency,
                        "source": (row.get("source") or "").strip(),
                        "source_url": (row.get("source_url") or "").strip() or None,
                    }
                )
        return ManualImportResult(rows=rows, errors=errors)

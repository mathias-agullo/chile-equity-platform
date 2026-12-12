"""Validaciones del motor: moneda, nominalidad, trazabilidad y fecha.

No convierten nada. Si una combinación no es válida, se rechaza con el motivo.
"""

from __future__ import annotations

from datetime import date

from app.domain.models import Assumption

DATE_GAP_DAYS = 60  # diferencia tolerada entre cierre de flujos y fecha de valorización


class InputError(ValueError):
    """Combinación de insumos que el motor no acepta."""


def check_currency(flow_currency: str, rates: dict[str, str | None]) -> None:
    """Rechaza tasas o crecimientos en una moneda distinta a la de los flujos."""
    flow = flow_currency.upper()
    bad = {name: cur.upper() for name, cur in rates.items() if cur and cur.upper() != flow}
    if bad:
        detail = ", ".join(f"{name} en {cur}" for name, cur in bad.items())
        raise InputError(
            f"Moneda incompatible: los flujos son en {flow} y {detail}. "
            "No se descuenta con tasas de otra moneda ni se hacen conversiones implícitas."
        )


def check_rate(name: str, a: Assumption) -> None:
    """Exige valor, fecha, nominalidad y procedencia (fuente o justificación)."""
    if a.value is None:
        raise InputError(f"Falta {name}.")
    if a.nominal is False:
        raise InputError(f"{name} es una tasa real; el modelo solo usa tasas nominales.")
    if a.as_of is None:
        raise InputError(f"{name} no tiene fecha.")
    if a.kind == "manual_assumption":
        if not a.rationale:
            raise InputError(f"{name}: supuesto manual sin justificación.")
    elif a.kind in ("observed", "computed") and not a.source:
        raise InputError(f"{name} no tiene fuente.")


def date_gap_note(price_date: date | None, fiscal_end: date) -> str | None:
    """Motivo para ocultar el potencial cuando la cotización y el valor no son comparables.

    El valor intrínseco no se mueve: no se capitaliza por el WACC para simular una fecha actual.
    """
    if price_date is None:
        return None
    gap = abs((price_date - fiscal_end).days)
    if gap <= DATE_GAP_DAYS:
        return None
    return (
        f"Potencial oculto: la cotización es del {price_date:%d-%m-%Y} y el valor se refiere al "
        f"cierre de flujos del {fiscal_end:%d-%m-%Y} ({gap / 365:.1f} años de diferencia). "
        "No se capitaliza el valor por el WACC; las fechas no son comparables."
    )

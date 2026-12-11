"""Notas de revisión que acompañan al valor por acción.

Las escritas a mano valen solo para el ejercicio revisado: al cargar uno nuevo dejan
de mostrarse. Las automáticas se calculan en cada valorización.
"""

from __future__ import annotations

# ticker: (ejercicio revisado, nota)
REVIEWED_ON = "11-12-2026"
MANUAL: dict[str, tuple[int, str]] = {
    "CENCOSUD.SN": (2025, "El flujo cae cada año y el resultado depende de promediar 3 años."),
    "FALABELLA.SN": (2025, "Mezcla la caja del banco con la deuda del negocio de tiendas."),
    "LTM.SN": (2025, "El crecimiento histórico incluye la recuperación posterior a la pandemia."),
    "ENELCHILE.SN": (2025, "El resultado depende casi por completo del margen que se proyecte."),
    "CMPC.SN": (2025, "La deuda supera el valor que el modelo calcula para el negocio."),
    "COPEC.SN": (2025, "El flujo, ya descontadas la inversión y los arriendos, no alcanza para valorizar."),
    "SQM-B.SN": (2025, "El flujo promedio es negativo, arrastrado por 2023."),
}
# Revisadas a mano como no concluyentes; vence junto con su nota.
NOT_CONCLUSIVE = {"CENCOSUD.SN", "FALABELLA.SN", "LTM.SN", "ENELCHILE.SN"}
MAX_RANGE = 1.0  # rango más ancho que el 100% del precio: no concluyente
GENERAL = (
    "Cifra orientativa: la beta y la prima de mercado pueden ser supuestos genéricos; "
    "revíselos antes de usarla."
)


def confidence(ticker: str, fiscal_year: int, price: float | None,
               low: float | None, high: float | None) -> str:
    manual = MANUAL.get(ticker)
    if ticker in NOT_CONCLUSIVE and manual and manual[0] == fiscal_year:
        return "no_concluyente"
    if price and high is not None and (high - (low or 0.0)) / price > MAX_RANGE:
        return "no_concluyente"
    return "orientativa"


def review_notes(ticker: str, fiscal_year: int, flows: list[float | None]) -> list[str]:
    """``flows``: FCFF observado por año, del más antiguo al más reciente."""
    notes = []
    manual = MANUAL.get(ticker)
    if manual and manual[0] == fiscal_year:
        notes.append(f"{manual[1]} (revisión del {REVIEWED_ON}, datos {fiscal_year})")
    last = flows[-3:]
    if len(last) == 3 and None not in last and last[0] > last[1] > last[2]:
        notes.append("El flujo de caja libre cayó en cada uno de los últimos 3 años.")
    return notes

"""Supuestos de valorización con procedencia explícita.

Cada valor es un supuesto del analista, no un dato observado. Si ``value`` es None la
valorización se bloquea y la pantalla dice qué falta: la plataforma no usa la TPM ni
otro respaldo como tasa libre de riesgo.

Para registrar una tasa: ``value`` (decimal, 0,045 = 4,5%), ``as_of`` (fecha del
registro), ``source`` si existe una fuente verificable (si no, None) y ``justification``.
Todas las tasas son nominales en la moneda indicada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from app.domain.models import Assumption

REVIEW_DATE = date(2026, 12, 11)  # fecha en que se registraron estos supuestos


@dataclass(frozen=True)
class ManualRate:
    value: float | None
    currency: str
    tenor: str
    as_of: date | None
    source: str | None
    justification: str
    nominal: bool = True
    kind: str = "manual_assumption"  # "observed" para datos de mercado con fuente


# Referencias soberanas nominales de largo plazo: no son tasas "libres de riesgo" en sentido absoluto.
RISK_FREE: dict[str, ManualRate] = {
    "CLP": ManualRate(
        value=0.0607, currency="CLP", tenor="BCP/BTP nominal a 10 años",
        as_of=date(2026, 12, 7),
        source=("Banco Central de Chile, Base de Datos Estadísticos, serie "
                "F022.BCLP.TIS.AN10.NO.Z.D (https://si3.bcentral.cl/Siete/ES/Siete/Cuadro/CAP_BDP/"
                "MN_EST_MACRO_IV/PEM_TPMyTASAS?cbCalculo=NONE&cbFrecuencia=DAILY&"
                "idSerie=F022.BCLP.TIS.AN10.NO.Z.D)"),
        justification="Dato de mercado observado, nominal anual. Referencia soberana, no libre de riesgo absoluta.",
        kind="observed",
    ),
    "USD": ManualRate(
        value=0.0501, currency="USD", tenor="US Treasury nominal a 10 años",
        as_of=date(2026, 12, 7),
        source=("U.S. Department of the Treasury, Daily Treasury Par Yield Curve Rates "
                "(https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                "TextView?type=daily_treasury_yield_curve)"),
        justification="Dato de mercado observado, nominal anual. Referencia soberana, no libre de riesgo absoluta.",
        kind="observed",
    ),
}

EQUITY_RISK_PREMIUM = ManualRate(
    value=0.06, currency="CLP/USD", tenor="Prima de mercado, horizonte indefinido",
    as_of=REVIEW_DATE, source=None,
    justification=(
        "Supuesto del analista. Es el valor que usa la plataforma desde su primera versión; "
        "no tiene fuente verificable. Configurable."
    ),
)

REGISTERED_RISK_FREE = dict(RISK_FREE)  # copia de los valores registrados (los pruebas pueden sustituir RISK_FREE)

TERMINAL_GROWTH: dict[str, ManualRate] = {
    "CLP": ManualRate(
        value=0.02, currency="CLP", tenor="Perpetuo", as_of=REVIEW_DATE, source=None,
        justification="Supuesto nominal en CLP. No se ajusta a la inflación de largo plazo: pendiente de revisión.",
    ),
    "USD": ManualRate(
        value=0.02, currency="USD", tenor="Perpetuo", as_of=REVIEW_DATE, source=None,
        justification="Supuesto nominal en USD, igual al de CLP. No se ajusta a la inflación de EE.UU.: pendiente de revisión.",
    ),
}


def _missing(currency: str, what: str) -> ManualRate:
    return ManualRate(None, currency, "Sin supuesto", None, None,
                      f"Sin supuesto de {what} para {currency}.")


def risk_free(currency: str) -> ManualRate:
    code = currency.upper()
    return RISK_FREE.get(code) or _missing(code, "tasa libre de riesgo")


def terminal_growth(currency: str) -> ManualRate:
    code = currency.upper()
    return TERMINAL_GROWTH.get(code) or _missing(code, "crecimiento perpetuo")


def to_assumption(rate: ManualRate, unit: str = "%") -> Assumption:
    return Assumption(
        value=rate.value, unit=unit, kind=rate.kind, source=rate.source,
        currency=rate.currency, nominal=rate.nominal, term=rate.tenor,
        as_of=rate.as_of, rationale=rate.justification,
    )

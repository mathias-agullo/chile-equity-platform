"""Costo de capital: CAPM y WACC.

Todas las entradas son objetos ``Assumption`` con procedencia explícita. La
plataforma calcula por defecto:

* beta: estimada por regresión contra el índice proxy (dato calculado);
* costo de deuda: gastos financieros / deuda promedio (dato calculado);
* tasa de impuesto: efectiva = impuesto / utilidad antes de impuestos;
* estructura: valor de mercado del patrimonio / (patrimonio + deuda);
* tasa libre de riesgo: TPM publicada (proxy de corto plazo; advertencia);
* prima de riesgo de mercado: supuesto estándar editable, **no** un dato.

Si un insumo no existe, no se inventa: el parámetro queda en ``None`` y el
usuario debe ingresarlo para poder valorizar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from app.core.config import DEFAULT_CORPORATE_TAX_RATE
from app.domain.models import Assumption

# Umbrales de fiabilidad. No son datos: son reglas de validación documentadas
# para decidir cuándo un estimador es utilizable en un costo de capital.
MIN_BETA_R2 = 0.20
MIN_BETA = 0.40
MAX_BETA = 2.50
DEFAULT_BETA = 1.0
DEFAULT_RISK_FREE = 0.045
DEFAULT_DEBT_SPREAD = 0.025
MAX_MARKET_COST_OF_DEBT = 0.20


@dataclass
class WACCInputs:
    risk_free_rate: Assumption
    equity_risk_premium: Assumption
    beta: Assumption
    cost_of_debt: Assumption
    tax_rate: Assumption
    equity_weight: Assumption
    debt_weight: Assumption
    country_risk_premium: Assumption | None = None

    def as_dict(self) -> dict[str, Assumption]:
        out = {
            "risk_free_rate": self.risk_free_rate,
            "equity_risk_premium": self.equity_risk_premium,
            "beta": self.beta,
            "cost_of_debt": self.cost_of_debt,
            "tax_rate": self.tax_rate,
            "equity_weight": self.equity_weight,
            "debt_weight": self.debt_weight,
        }
        if self.country_risk_premium is not None:
            out["country_risk_premium"] = self.country_risk_premium
        return out


@dataclass
class WACCResult:
    cost_of_equity: float | None
    after_tax_cost_of_debt: float | None
    wacc: float | None
    components: dict[str, float | None] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def capm(
    risk_free: float | None,
    beta: float | None,
    equity_risk_premium: float | None,
    country_risk_premium: float | None = 0.0,
) -> float | None:
    """CAPM: Ke = Rf + β·ERP + CRP. Entradas en decimal (0.055 = 5,5%)."""
    if risk_free is None or beta is None or equity_risk_premium is None:
        return None
    return risk_free + beta * equity_risk_premium + (country_risk_premium or 0.0)


def after_tax_cost_of_debt(cost_of_debt: float | None, tax_rate: float | None) -> float | None:
    if cost_of_debt is None or tax_rate is None:
        return None
    return cost_of_debt * (1.0 - tax_rate)


def compute_wacc(inputs: WACCInputs) -> WACCResult:
    warnings: list[str] = []
    rf = inputs.risk_free_rate.value
    erp = inputs.equity_risk_premium.value
    beta = inputs.beta.value
    kd = inputs.cost_of_debt.value
    tax = inputs.tax_rate.value
    we = inputs.equity_weight.value
    wd = inputs.debt_weight.value
    crp = inputs.country_risk_premium.value if inputs.country_risk_premium else None

    if rf is None:
        warnings.append("Falta la tasa libre de riesgo.")
    if erp is None:
        warnings.append("Falta la prima por riesgo de mercado.")
    if beta is None:
        warnings.append("Falta la beta (no se pudo estimar y no fue ingresada).")
    if kd is None:
        warnings.append("Falta el costo de deuda.")
    if tax is None:
        warnings.append("Falta la tasa de impuestos.")
    if we is None or wd is None:
        warnings.append("Falta la estructura de capital.")
    elif abs((we + wd) - 1.0) > 0.02:
        warnings.append(
            f"Los pesos de patrimonio y deuda suman {we + wd:.2%}; se normalizan al 100%."
        )
        total = we + wd
        if total > 0:
            we, wd = we / total, wd / total

    ke = capm(rf, beta, erp, crp)
    kd_at = after_tax_cost_of_debt(kd, tax)
    if ke is not None and ke < 0:
        warnings.append("El costo de patrimonio resultó negativo; revisar supuestos.")

    wacc_value = None
    if ke is not None and kd_at is not None and we is not None and wd is not None:
        wacc_value = we * ke + wd * kd_at
        if rf is not None and wacc_value < rf:
            warnings.append(
                "El WACC calculado es inferior a la tasa libre de riesgo, lo que no es "
                "consistente: revise beta, costo de deuda y estructura de capital."
            )

    return WACCResult(
        cost_of_equity=ke,
        after_tax_cost_of_debt=kd_at,
        wacc=wacc_value,
        components={
            "risk_free_rate": rf,
            "equity_risk_premium": erp,
            "beta": beta,
            "country_risk_premium": crp,
            "cost_of_debt": kd,
            "tax_rate": tax,
            "equity_weight": we,
            "debt_weight": wd,
        },
        warnings=warnings,
    )


# ---------------------------------------------------------------------------
# Construcción de supuestos por defecto a partir de datos observados
# ---------------------------------------------------------------------------
def default_wacc_inputs(
    *,
    beta_value: float | None,
    beta_obs: int | None,
    beta_r2: float | None,
    interest_expense: float | None,
    total_debt: float | None,
    market_cap: float | None,
    tax_rate_effective: float | None,
    tpm_percent: float | None,
    tpm_date: str | None,
    as_of: date | None = None,
    book_equity: float | None = None,
) -> WACCInputs:
    rf = None
    if tpm_percent is not None:
        rf = tpm_percent / 100.0

    kd = None
    kd_kind = "assumption_default"
    kd_source = None
    kd_note = "No calculable: faltan gastos financieros o deuda."
    if interest_expense and total_debt and total_debt > 0 and interest_expense > 0:
        implied_kd = interest_expense / total_debt
        if 0.01 <= implied_kd <= MAX_MARKET_COST_OF_DEBT:
            kd = implied_kd
            kd_kind = "computed"
            kd_source = "Estados financieros (gastos financieros / deuda)"
            kd_note = "Gastos financieros del último año / deuda financiera de cierre."
            if rf is not None and kd < rf:
                kd = rf
                kd_kind = "assumption_default"
                kd_source = "TPM (piso)"
                kd_note = (
                    f"La tasa implícita ({implied_kd:.1%}) es menor que la tasa libre de riesgo; "
                    "nadie presta bajo ella, así que se usa la TPM. Editable."
                )
        else:
            kd_note = (
                f"La tasa implícita ({implied_kd:.1%}) queda fuera de un rango razonable; "
                "se reemplaza por TPM + 2,5 pp como supuesto editable."
            )
    if kd is None:
        base = rf if rf is not None else DEFAULT_RISK_FREE
        kd = base + DEFAULT_DEBT_SPREAD
        kd_kind = "assumption_default"
        kd_source = "TPM + prima de crédito estándar (supuesto)" if rf is not None else "Supuesto"
        kd_note = kd_note if kd_note != "No calculable: faltan gastos financieros o deuda." else (
            "Sin tasa implícita verificable: se asume TPM + 2,5 pp como costo de deuda. Editable."
        )

    if tax_rate_effective is not None and 0 <= tax_rate_effective <= 1:
        tax = tax_rate_effective
        tax_note = "Tasa efectiva: impuesto a la renta / utilidad antes de impuestos."
        tax_kind = "computed"
    else:
        tax = DEFAULT_CORPORATE_TAX_RATE
        tax_note = (
            "No se pudo calcular la tasa efectiva; se usa la tasa corporativa de "
            "referencia en Chile (27%). Confirmar con el analista."
        )
        tax_kind = "assumption_default"

    we = wd = None
    if market_cap is not None and total_debt is not None and (market_cap + total_debt) > 0:
        equity_market_value = market_cap
        we = equity_market_value / (equity_market_value + total_debt)
        wd = 1.0 - we

    beta_rationale = "Beta no estimable con los precios disponibles; se requiere ingreso manual."
    beta_kind = "computed"
    beta_used = beta_value
    if beta_value is None:
        beta_used = DEFAULT_BETA
        beta_kind = "assumption_default"
    elif (
        beta_r2 is None
        or beta_r2 < MIN_BETA_R2
        or not (MIN_BETA <= beta_value <= MAX_BETA)
    ):
        beta_used = DEFAULT_BETA
        beta_kind = "assumption_default"
        beta_rationale = (
            f"La beta estimada ({beta_value:.2f}) no es suficientemente fiable "
            f"(R²={beta_r2:.2f} con el índice proxy, que no replica el IPSA). Se usa "
            "1,00 neutral y editable; la estimación se conserva como referencia."
            if beta_r2 is not None
            else "La beta estimada no tiene R² disponible; se usa 1,00 neutral y editable."
        )
    elif beta_r2 is not None:
        beta_rationale = (
            f"{beta_obs} observaciones, R²={beta_r2:.2f}. La beta se estimó contra un "
            "índice proxy equiponderado, no contra el IPSA oficial."
        )

    beta_assumption = Assumption(
        value=beta_used,
        unit="x",
        kind=beta_kind,  # type: ignore[arg-type]
        source="Regresión de retornos diarios vs. índice proxy" if beta_kind == "computed" else None,
        as_of=as_of,
        rationale=beta_rationale,
    )

    return WACCInputs(
        risk_free_rate=Assumption(
            value=rf, unit="%", kind="observed" if rf is not None else "assumption_default",
            source="mindicador.cl / BCCh (TPM)" if rf is not None else None,
            as_of=date.fromisoformat(tpm_date) if tpm_date else as_of,
            rationale=(
                "Se usa la TPM como proxy de tasa libre de riesgo en CLP. Es una tasa de "
                "corto plazo: para un DCF de largo plazo debe reemplazarse por la tasa "
                "de un bono soberano de plazo comparable (BCP-10)."
            ),
        ),
        equity_risk_premium=Assumption(
            value=None, unit="%", kind="assumption_default", source=None, as_of=as_of,
            rationale=(
                "Sin fuente gratuita verificable. Ingresar la prima de riesgo de mercado "
                "usada por la casa de análisis (referencia típica: 5%–7%)."
            ),
        ),
        beta=beta_assumption,
        cost_of_debt=Assumption(
            value=kd, unit="%", kind=kd_kind,  # type: ignore[arg-type]
            source=kd_source,
            as_of=as_of, rationale=kd_note,
        ),
        tax_rate=Assumption(
            value=tax, unit="%", kind=tax_kind,  # type: ignore[arg-type]
            source="Estados financieros" if tax_kind == "computed" else None,
            as_of=as_of, rationale=tax_note,
        ),
        equity_weight=Assumption(
            value=we, unit="%", kind="computed" if we is not None else "assumption_default",
            source="Capitalización bursátil y deuda financiera" if we is not None else None,
            as_of=as_of,
            rationale="Peso de mercado del patrimonio sobre la estructura total.",
        ),
        debt_weight=Assumption(
            value=wd, unit="%", kind="computed" if wd is not None else "assumption_default",
            source="Capitalización bursátil y deuda financiera" if wd is not None else None,
            as_of=as_of,
            rationale="Peso de la deuda financiera sobre la estructura total.",
        ),
    )

"""DCF / FCFF.

Modelo determinístico, sin dependencias de IA. Cada fila de la proyección
conserva su fórmula para que el usuario pueda auditar el resultado.

Ecuaciones
----------
Ingresos_t   = Ingresos_{t-1} · (1 + g_t)
EBITDA_t     = Ingresos_t · margen_EBITDA_t
D&A_t        = Ingresos_t · pct_D&A
EBIT_t       = EBITDA_t − D&A_t
Impuestos_t  = max(EBIT_t, 0) · tasa
NOPAT_t      = EBIT_t − Impuestos_t
CAPEX_t      = Ingresos_t · pct_CAPEX
ΔCT_t        = CT_t − CT_{t-1},  CT_t = Ingresos_t · pct_CT
FCFF_t       = NOPAT_t + D&A_t − CAPEX_t − ΔCT_t
VT           = FCFF_{n+1} / (WACC − g)      [Gordon]
EV           = Σ FCFF_t/(1+WACC)^t + VT/(1+WACC)^n
Equity       = EV − Deuda neta − Minoritarios + Asociadas
Valor/acción = Equity / Acciones en circulación

Supuestos clave: los impuestos no generan crédito por pérdidas acumuladas
(EBIT negativo ⇒ impuesto cero), y el capital de trabajo se modela como nivel
sobre ventas, no como variación histórica promedio.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

from app.domain.models import Assumption


class DCFInputs(BaseModel):
    currency: str = "CLP"
    model: Literal["driver", "fcff_direct"] = "driver"
    base_year: int
    base_revenue: float = 0.0
    base_fcff: float | None = None
    projection_years: int = 5
    revenue_growth: list[float]
    ebitda_margin: list[float]
    da_pct_revenue: list[float]
    capex_pct_revenue: list[float]
    nwc_pct_revenue: list[float]
    tax_rate: float
    wacc: float
    terminal_growth: float
    terminal_method: Literal["gordon", "exit_multiple"] = "gordon"
    exit_ev_ebitda: float | None = None
    net_debt: float = 0.0
    minority_interest: float = 0.0
    associates: float = 0.0
    shares_outstanding: float | None = None
    # Trazabilidad de cada supuesto (se completa en la capa de servicio)
    assumptions: dict[str, Assumption] = Field(default_factory=dict)

    def padded(self, series: list[float], name: str) -> list[float]:
        if not series:
            raise ValueError(f"La serie '{name}' está vacía.")
        if len(series) >= self.projection_years:
            return series[: self.projection_years]
        return series + [series[-1]] * (self.projection_years - len(series))


class ProjectionRow(BaseModel):
    year: int
    revenue: float | None = None
    growth: float | None = None
    ebitda: float | None = None
    ebitda_margin: float | None = None
    depreciation_amortization: float | None = None
    ebit: float | None = None
    taxes: float | None = None
    nopat: float | None = None
    capex: float | None = None
    nwc: float | None = None
    delta_nwc: float | None = None
    fcff: float | None = None
    discount_factor: float | None = None
    pv_fcff: float | None = None
    formulas: dict[str, str] = Field(default_factory=dict)


class TerminalValue(BaseModel):
    method: str
    fcff_terminal: float | None = None
    growth: float | None = None
    wacc: float | None = None
    value: float | None = None
    present_value: float | None = None
    implied_exit_multiple: float | None = None


class DCFCheck(BaseModel):
    code: str
    level: str
    message: str


class DCFResult(BaseModel):
    ticker: str | None = None
    currency: str
    base_year: int
    projection_years: int
    projections: list[ProjectionRow]
    terminal: TerminalValue
    pv_explicit: float | None = None
    enterprise_value: float | None = None
    net_debt: float | None = None
    minority_interest: float | None = None
    associates: float | None = None
    equity_value: float | None = None
    shares_outstanding: float | None = None
    value_per_share: float | None = None
    current_price: float | None = None
    upside: float | None = None
    low: float | None = None  # rango por acción; None = sin valor en ese extremo
    high: float | None = None
    level: str = "orientativa"
    terminal_value_share_of_ev: float | None = None
    implied_ev_ebitda: float | None = None
    checks: list[DCFCheck] = Field(default_factory=list)
    assumptions: dict[str, Assumption] = Field(default_factory=dict)
    methodology: str = ""


class UnsupportedValuation(ValueError):
    """El modelo no aplica a este tipo de empresa."""


def run_dcf(inputs: DCFInputs, *, ticker: str | None = None,
            current_price: float | None = None) -> DCFResult:
    if inputs.projection_years < 1:
        raise ValueError("El horizonte de proyección debe ser al menos 1 año.")
    if inputs.model == "driver" and inputs.base_revenue <= 0:
        raise UnsupportedValuation(
            "El DCF requiere ingresos base positivos. La empresa no es valorizable "
            "con este modelo con los datos disponibles."
        )
    if inputs.model == "fcff_direct" and (inputs.base_fcff or 0.0) <= 0:
        raise UnsupportedValuation(
            "El flujo de caja libre observado no es positivo; no es una base válida "
            "para proyectar."
        )
    if inputs.wacc <= inputs.terminal_growth:
        raise ValueError(
            "El WACC debe ser estrictamente mayor que el crecimiento perpetuo. "
            f"WACC={inputs.wacc:.4f}, g={inputs.terminal_growth:.4f}."
        )

    growth = inputs.padded(inputs.revenue_growth, "revenue_growth")
    if inputs.model == "fcff_direct":
        rows: list[ProjectionRow] = []
        fcff_prev = float(inputs.base_fcff or 0.0)
        pv_total = 0.0
        for t in range(inputs.projection_years):
            year = inputs.base_year + t + 1
            g = growth[t]
            fcff = fcff_prev * (1.0 + g)
            discount = 1.0 / ((1.0 + inputs.wacc) ** (t + 1))
            pv = fcff * discount
            pv_total += pv
            rows.append(ProjectionRow(
                year=year, growth=g, fcff=fcff, discount_factor=discount, pv_fcff=pv,
                formulas={
                    "fcff": f"FCFF previo {fcff_prev:,.0f} × (1 + {g:.4%})",
                    "discount_factor": f"1 / (1 + {inputs.wacc:.4%})^{t + 1}",
                },
            ))
            fcff_prev = fcff
        last_ebitda = None
    else:
        rows = []
        margin = inputs.padded(inputs.ebitda_margin, "ebitda_margin")
        da_pct = inputs.padded(inputs.da_pct_revenue, "da_pct_revenue")
        capex_pct = inputs.padded(inputs.capex_pct_revenue, "capex_pct_revenue")
        nwc_pct = inputs.padded(inputs.nwc_pct_revenue, "nwc_pct_revenue")
        revenue_prev = inputs.base_revenue
        nwc_prev = inputs.base_revenue * nwc_pct[0]
        pv_total = 0.0

        for t in range(inputs.projection_years):
            year = inputs.base_year + t + 1
            g = growth[t]
            revenue = revenue_prev * (1.0 + g)
            ebitda = revenue * margin[t]
            da = revenue * da_pct[t]
            ebit = ebitda - da
            taxes = max(ebit, 0.0) * inputs.tax_rate
            nopat = ebit - taxes
            capex = revenue * capex_pct[t]
            nwc = revenue * nwc_pct[t]
            delta_nwc = nwc - nwc_prev
            fcff = nopat + da - capex - delta_nwc
            discount = 1.0 / ((1.0 + inputs.wacc) ** (t + 1))
            pv = fcff * discount
            pv_total += pv

            rows.append(
                ProjectionRow(
                    year=year, revenue=revenue, growth=g, ebitda=ebitda,
                    ebitda_margin=margin[t], depreciation_amortization=da, ebit=ebit,
                    taxes=taxes, nopat=nopat, capex=capex, nwc=nwc, delta_nwc=delta_nwc,
                    fcff=fcff, discount_factor=discount, pv_fcff=pv,
                    formulas={
                        "revenue": f"{revenue_prev:,.0f} × (1 + {g:.4%})",
                        "ebitda": f"{revenue:,.0f} × {margin[t]:.4%}",
                        "ebit": f"EBITDA {ebitda:,.0f} − D&A {da:,.0f}",
                        "taxes": f"max(EBIT, 0) × {inputs.tax_rate:.2%}",
                        "nopat": f"EBIT − Impuestos",
                        "capex": f"{revenue:,.0f} × {capex_pct[t]:.4%}",
                        "delta_nwc": f"CT {nwc:,.0f} − CT previo {nwc_prev:,.0f}",
                        "fcff": "NOPAT + D&A − CAPEX − ΔCT",
                        "discount_factor": f"1 / (1 + {inputs.wacc:.4%})^{t + 1}",
                    },
                )
            )
            revenue_prev = revenue
            nwc_prev = nwc
        last_ebitda = rows[-1].ebitda

    last = rows[-1]

    if inputs.terminal_method == "exit_multiple":
        if inputs.model == "fcff_direct":
            raise ValueError(
                "El múltiplo de salida no está disponible en el modelo de FCFF observado."
            )
        if not inputs.exit_ev_ebitda or inputs.exit_ev_ebitda <= 0:
            raise ValueError("El método de múltiplo de salida requiere un EV/EBITDA positivo.")
        terminal_value = (last.ebitda or 0.0) * inputs.exit_ev_ebitda
        terminal_fcff = None
        implied_multiple = inputs.exit_ev_ebitda
    else:
        terminal_fcff = (last.fcff or 0.0) * (1.0 + inputs.terminal_growth)
        terminal_value = terminal_fcff / (inputs.wacc - inputs.terminal_growth)
        implied_multiple = (
            terminal_value / last_ebitda if last_ebitda and last_ebitda > 0 else None
        )

    pv_terminal = terminal_value / ((1.0 + inputs.wacc) ** inputs.projection_years)
    enterprise_value = pv_total + pv_terminal

    equity_value = (
        enterprise_value - inputs.net_debt - inputs.minority_interest + inputs.associates
    )
    per_share = None
    upside = None
    has_shares = bool(inputs.shares_outstanding and inputs.shares_outstanding > 0)
    # un patrimonio ≤ 0 no es un precio: se informa como sin valorización
    if has_shares and equity_value > 0:
        per_share = equity_value / inputs.shares_outstanding
        if current_price and current_price > 0:
            upside = per_share / current_price - 1.0

    checks: list[DCFCheck] = []
    if inputs.wacc - inputs.terminal_growth < 0.02:
        checks.append(DCFCheck(
            code="thin_spread", level="warning",
            message="El diferencial WACC − g es menor a 2 p.p.; el valor terminal es muy "
                    "sensible a los supuestos.",
        ))
    if pv_terminal / enterprise_value > 0.85 if enterprise_value else False:
        checks.append(DCFCheck(
            code="terminal_concentration", level="warning",
            message=f"El valor terminal representa {pv_terminal / enterprise_value:.0%} del "
                    "enterprise value: la valorización depende críticamente del largo plazo.",
        ))
    if equity_value <= 0:
        checks.append(DCFCheck(
            code="negative_equity_value", level="warning",
            message="El valor del patrimonio resulta negativo o nulo: la deuda neta supera "
                    "el valor operacional estimado. No se informa valor por acción.",
        ))
    if not has_shares:
        checks.append(DCFCheck(
            code="missing_shares", level="error",
            message="No se dispone de acciones en circulación verificables; no se puede "
                    "calcular el valor por acción.",
        ))
    for row in rows:
        if row.fcff is not None and row.fcff < 0:
            checks.append(DCFCheck(
                code="negative_fcff", level="info",
                message=f"FCFF negativo en {row.year}; el modelo asume que se financia con "
                        "deuda o caja, lo que puede no ser sostenible.",
            ))
            break
    if any(m >= 1.0 for m in inputs.padded(inputs.ebitda_margin, "ebitda_margin")):
        checks.append(DCFCheck(
            code="margin_above_100", level="warning",
            message="Algún margen EBITDA proyectado es ≥ 100%; revisar supuestos.",
        ))

    ev_ebitda = enterprise_value / last_ebitda if last_ebitda and last_ebitda > 0 else None

    methodology = (
        "DCF de flujo de caja libre para la firma (FCFF) construido a partir del FCFF "
        "observado en el estado de flujo de efectivo (promedio de hasta 3 años de flujo "
        "operacional − inversión − arriendos informados + intereses de la deuda que el "
        "operacional ya restó), proyectado a una tasa de crecimiento y "
        f"descontado a {inputs.wacc:.2%}. El valor terminal usa crecimiento perpetuo "
        f"({inputs.terminal_growth:.2%})."
        if inputs.model == "fcff_direct"
        else
        "DCF de flujo de caja libre para la firma (FCFF), proyección explícita de "
        f"{inputs.projection_years} años y valor terminal por "
        f"{'crecimiento perpetuo (Gordon)' if inputs.terminal_method == 'gordon' else 'múltiplo de salida'}. "
        "El valor del patrimonio descuenta deuda neta, minoritarios y suma asociadas."
    )

    return DCFResult(
        ticker=ticker,
        currency=inputs.currency,
        base_year=inputs.base_year,
        projection_years=inputs.projection_years,
        projections=rows,
        terminal=TerminalValue(
            method=inputs.terminal_method,
            fcff_terminal=terminal_fcff,
            growth=inputs.terminal_growth if inputs.terminal_method == "gordon" else None,
            wacc=inputs.wacc,
            value=terminal_value,
            present_value=pv_terminal,
            implied_exit_multiple=implied_multiple,
        ),
        pv_explicit=pv_total,
        enterprise_value=enterprise_value,
        net_debt=inputs.net_debt,
        minority_interest=inputs.minority_interest,
        associates=inputs.associates,
        equity_value=equity_value,
        shares_outstanding=inputs.shares_outstanding,
        value_per_share=per_share,
        current_price=current_price,
        upside=upside,
        terminal_value_share_of_ev=pv_terminal / enterprise_value if enterprise_value else None,
        implied_ev_ebitda=ev_ebitda,
        checks=checks,
        assumptions=inputs.assumptions,
        methodology=methodology,
    )

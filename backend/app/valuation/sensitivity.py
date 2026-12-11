"""Sensibilidad y escenarios del DCF.

Las matrices se recalculan con el mismo motor ``run_dcf`` para evitar
divergencias entre el caso base y la sensibilidad. Cada celda es un resultado
completo reducido a valor por acción o enterprise value.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.valuation.dcf import DCFInputs, run_dcf

ParamName = Literal["wacc", "terminal_growth", "ebitda_margin", "revenue_growth"]


class SensitivityMatrix(BaseModel):
    row_param: str
    col_param: str
    row_label: str
    col_label: str
    row_values: list[float]
    col_values: list[float]
    metric: str = "value_per_share"
    values: list[list[float | None]] = Field(default_factory=list)
    base_cell: tuple[int, int] | None = None


class ScenarioResult(BaseModel):
    name: str
    description: str
    value_per_share: float | None = None
    enterprise_value: float | None = None
    equity_value: float | None = None
    wacc: float | None = None
    terminal_growth: float | None = None
    revenue_growth: float | None = None
    ebitda_margin: float | None = None
    upside: float | None = None


class ScenarioSet(BaseModel):
    scenarios: list[ScenarioResult]
    current_price: float | None = None
    currency: str


def _with(inputs: DCFInputs, param: ParamName, value: float) -> DCFInputs:
    clone = inputs.model_copy(deep=True)
    if param == "wacc":
        clone.wacc = value
    elif param == "terminal_growth":
        clone.terminal_growth = value
    elif param == "ebitda_margin":
        clone.ebitda_margin = [value] * clone.projection_years
    elif param == "revenue_growth":
        clone.revenue_growth = [value] * clone.projection_years
    return clone


def two_way(
    inputs: DCFInputs,
    row_param: ParamName,
    col_param: ParamName,
    row_values: list[float],
    col_values: list[float],
    *,
    metric: Literal["value_per_share", "enterprise_value"] = "value_per_share",
    current_price: float | None = None,
) -> SensitivityMatrix:
    labels = {
        "wacc": "WACC",
        "terminal_growth": "Crecimiento perpetuo (g)",
        "ebitda_margin": "Margen EBITDA",
        "revenue_growth": "Crecimiento de ingresos",
    }
    grid: list[list[float | None]] = []
    base_row = base_col = None
    for ri, rv in enumerate(row_values):
        row: list[float | None] = []
        for ci, cv in enumerate(col_values):
            try:
                candidate = _with(_with(inputs, row_param, rv), col_param, cv)
                result = run_dcf(candidate, current_price=current_price)
                row.append(
                    result.value_per_share if metric == "value_per_share"
                    else result.enterprise_value
                )
            except (ValueError, ZeroDivisionError):
                row.append(None)
            if _close(rv, _current(inputs, row_param)) and _close(cv, _current(inputs, col_param)):
                base_row, base_col = ri, ci
        grid.append(row)

    return SensitivityMatrix(
        row_param=row_param, col_param=col_param,
        row_label=labels[row_param], col_label=labels[col_param],
        row_values=row_values, col_values=col_values,
        metric=metric, values=grid,
        base_cell=(base_row, base_col) if base_row is not None and base_col is not None else None,
    )


def _current(inputs: DCFInputs, param: ParamName) -> float:
    if param == "wacc":
        return inputs.wacc
    if param == "terminal_growth":
        return inputs.terminal_growth
    if param == "ebitda_margin":
        return inputs.ebitda_margin[0]
    return inputs.revenue_growth[0]


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= 1e-6  # los ejes vienen redondeados a 6 decimales


# ---------------------------------------------------------------------------
# Escenarios
# ---------------------------------------------------------------------------
SCENARIO_DEFS = {
    "pessimistic": {
        "label": "Pesimista",
        "description": "Crecimiento y margen menores; mayor costo de capital y menor g perpetuo.",
        "growth_delta": -0.03, "margin_delta": -0.02, "wacc_delta": 0.01, "g_delta": -0.005,
    },
    "base": {
        "label": "Base",
        "description": "Supuestos centrales del modelo.",
        "growth_delta": 0.0, "margin_delta": 0.0, "wacc_delta": 0.0, "g_delta": 0.0,
    },
    "optimistic": {
        "label": "Optimista",
        "description": "Crecimiento y margen mayores; menor costo de capital y mayor g perpetuo.",
        "growth_delta": 0.03, "margin_delta": 0.02, "wacc_delta": -0.01, "g_delta": 0.005,
    },
}


def scenarios(inputs: DCFInputs, current_price: float | None = None) -> ScenarioSet:
    out: list[ScenarioResult] = []
    for key, spec in SCENARIO_DEFS.items():
        clone = inputs.model_copy(deep=True)
        clone.revenue_growth = [g + spec["growth_delta"] for g in inputs.padded(
            inputs.revenue_growth, "revenue_growth")]
        clone.ebitda_margin = [m + spec["margin_delta"] for m in inputs.padded(
            inputs.ebitda_margin, "ebitda_margin")]
        clone.wacc = max(inputs.wacc + spec["wacc_delta"], 0.01)
        clone.terminal_growth = inputs.terminal_growth + spec["g_delta"]
        if clone.wacc <= clone.terminal_growth:
            clone.terminal_growth = clone.wacc - 0.01
        has_margin = inputs.model == "driver"
        description = spec["description"]
        if not has_margin:
            description = description.replace(" y margen", "")
        try:
            result = run_dcf(clone, current_price=current_price)
            out.append(
                ScenarioResult(
                    name=spec["label"], description=description,
                    value_per_share=result.value_per_share,
                    enterprise_value=result.enterprise_value,
                    equity_value=result.equity_value,
                    wacc=clone.wacc, terminal_growth=clone.terminal_growth,
                    revenue_growth=clone.revenue_growth[0],
                    ebitda_margin=clone.ebitda_margin[0] if has_margin else None,
                    upside=result.upside,
                )
            )
        except ValueError as exc:
            out.append(
                ScenarioResult(name=spec["label"], description=f"No calculable: {exc}")
            )
    return ScenarioSet(scenarios=out, current_price=current_price, currency=inputs.currency)

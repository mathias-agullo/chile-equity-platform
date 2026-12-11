"""Motor de indicadores financieros.

Convenciones:

* Los porcentajes se expresan en puntos porcentuales (15.2 = 15,2%).
* Los múltiplos en veces (x) y los montos en la moneda de reporte del período.
* Saldos de balance se promedian con el período anterior cuando existe. Si no,
  se usa el saldo de cierre y se marca ``quality="medium"``.
* Denominador cero, negativo o ausente **no** produce 0 ni infinito: produce
  ``None`` con estado y motivo explícitos.

Cada indicador declara su fórmula y los insumos usados, de modo que la interfaz
pueda mostrar la trazabilidad completa.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from app.analytics.panel import FinancialPanel
from app.domain.enums import Applicability, MetricStatus, RatioCategory
from app.domain.models import MetricOut, RatioSeries


@dataclass(frozen=True)
class RawMetric:
    value: float | None
    status: MetricStatus = MetricStatus.OK
    reason: str | None = None
    inputs: dict[str, float | None] | None = None
    quality: str = "high"
    quality_notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class RatioDef:
    key: str
    label: str
    category: RatioCategory
    unit: str
    formula: str
    description: str
    fn: Callable[[FinancialPanel, int], RawMetric]
    applicability: Applicability = Applicability.ALL


# ---------------------------------------------------------------------------
# Utilidades numéricas
# ---------------------------------------------------------------------------
def _safe_div(num: float | None, den: float | None, *, require_positive_den: bool = True,
              require_positive_num: bool = False) -> tuple[float | None, MetricStatus, str | None]:
    if num is None or den is None:
        return None, MetricStatus.INSUFFICIENT_DATA, "Faltan datos para calcular el indicador."
    if require_positive_den and den <= 0:
        return None, MetricStatus.UNDEFINED, (
            "El denominador es cero o negativo; el indicador no tiene interpretación."
        )
    if require_positive_num and num <= 0:
        return None, MetricStatus.UNDEFINED, (
            "El numerador es cero o negativo; el múltiplo no es interpretable."
        )
    return num / den, MetricStatus.OK, None


def _pct(value: float | None) -> float | None:
    return None if value is None else value * 100.0


def _avg(panel: FinancialPanel, item: str, idx: int) -> tuple[float | None, bool]:
    return panel.average(item, idx)


def _eff_tax_rate(panel: FinancialPanel, idx: int, fallback: float = 0.27) -> tuple[float, str]:
    pretax = panel.get("pretax_income", idx)
    tax = panel.get("income_tax", idx)
    if pretax and tax is not None and pretax > 0:
        rate = tax / pretax
        if -0.05 <= rate <= 1.0:
            return rate, "computed"
    return fallback, "assumption_default"


def _net_income_for_equity(panel: FinancialPanel, idx: int) -> float | None:
    value = panel.get("net_income_parent", idx)
    return value if value is not None else panel.get("net_income", idx)


# ---------------------------------------------------------------------------
# Definiciones
# ---------------------------------------------------------------------------
def _gross_margin(p: FinancialPanel, i: int) -> RawMetric:
    rev, gp = p.get("revenue", i), p.get("gross_profit", i)
    v, s, r = _safe_div(gp, rev)
    return RawMetric(_pct(v), s, r, {"gross_profit": gp, "revenue": rev})


def _ebitda_margin(p: FinancialPanel, i: int) -> RawMetric:
    rev = p.get("revenue", i)
    ebitda, source = p.ebitda(i)
    v, s, r = _safe_div(ebitda, rev)
    notes = (f"EBITDA {'derivado (EBIT + D&A)' if source == 'derived' else 'reportado'}.",)
    return RawMetric(_pct(v), s, r, {"ebitda": ebitda, "revenue": rev},
                     quality="medium" if source == "derived" else "high", quality_notes=notes)


def _ebit_margin(p: FinancialPanel, i: int) -> RawMetric:
    rev, ebit = p.get("revenue", i), p.get("ebit", i)
    v, s, r = _safe_div(ebit, rev)
    return RawMetric(_pct(v), s, r, {"ebit": ebit, "revenue": rev})


def _net_margin(p: FinancialPanel, i: int) -> RawMetric:
    rev = p.get("revenue", i)
    ni = _net_income_for_equity(p, i)
    v, s, r = _safe_div(ni, rev)
    return RawMetric(_pct(v), s, r, {"net_income": ni, "revenue": rev})


def _roe(p: FinancialPanel, i: int) -> RawMetric:
    ni = _net_income_for_equity(p, i)
    equity, averaged = _avg(p, "equity_parent", i)
    v, s, r = _safe_div(ni, equity)
    notes = () if averaged else ("No hay período anterior suficiente: se usó patrimonio de cierre.",)
    return RawMetric(_pct(v), s, r, {"net_income": ni, "equity_parent": equity},
                     quality="high" if averaged else "medium", quality_notes=notes)


def _roa(p: FinancialPanel, i: int) -> RawMetric:
    ni = p.get("net_income", i)
    assets, averaged = _avg(p, "total_assets", i)
    v, s, r = _safe_div(ni, assets)
    notes = () if averaged else ("No hay período anterior suficiente: se usó activo de cierre.",)
    return RawMetric(_pct(v), s, r, {"net_income": ni, "total_assets": assets},
                     quality="high" if averaged else "medium", quality_notes=notes)


def _roic(p: FinancialPanel, i: int) -> RawMetric:
    ebit = p.get("ebit", i)
    tax_rate, tax_source = _eff_tax_rate(p, i)
    debt, _ = _avg(p, "total_debt", i)
    equity, _ = _avg(p, "total_equity", i)
    cash = p.get("cash_and_equivalents", i) or 0.0
    sti = p.get("short_term_investments", i) or 0.0
    if ebit is None or debt is None or equity is None:
        return RawMetric(None, MetricStatus.INSUFFICIENT_DATA,
                         "Faltan EBIT, deuda o patrimonio para calcular el capital invertido.",
                         {"ebit": ebit, "total_debt": debt, "total_equity": equity})
    invested = debt + equity - cash - sti
    nopat = ebit * (1 - tax_rate)
    v, s, r = _safe_div(nopat, invested)
    notes = [f"Tasa de impuesto {'efectiva' if tax_source == 'computed' else 'por defecto (27%)'}."]
    return RawMetric(_pct(v), s, r,
                     {"nopat": nopat, "invested_capital": invested, "tax_rate": tax_rate},
                     quality="high" if tax_source == "computed" else "medium",
                     quality_notes=tuple(notes))


def _current_ratio(p: FinancialPanel, i: int) -> RawMetric:
    ca, cl = p.get("current_assets", i), p.get("current_liabilities", i)
    v, s, r = _safe_div(ca, cl)
    return RawMetric(v, s, r, {"current_assets": ca, "current_liabilities": cl})


def _quick_ratio(p: FinancialPanel, i: int) -> RawMetric:
    ca, inv, cl = p.get("current_assets", i), p.get("inventory", i), p.get("current_liabilities", i)
    if ca is None or cl is None:
        return RawMetric(None, MetricStatus.INSUFFICIENT_DATA,
                         "Faltan activos o pasivos corrientes.",
                         {"current_assets": ca, "current_liabilities": cl})
    if inv is None:
        return RawMetric(None, MetricStatus.INSUFFICIENT_DATA,
                         "No se dispone de inventarios; no se asume cero.",
                         {"current_assets": ca, "current_liabilities": cl})
    v, s, r = _safe_div(ca - inv, cl)
    return RawMetric(v, s, r, {"current_assets": ca, "inventory": inv, "current_liabilities": cl})


def _working_capital(p: FinancialPanel, i: int) -> RawMetric:
    ca, cl = p.get("current_assets", i), p.get("current_liabilities", i)
    if ca is None or cl is None:
        return RawMetric(None, MetricStatus.INSUFFICIENT_DATA,
                         "Faltan activos o pasivos corrientes.",
                         {"current_assets": ca, "current_liabilities": cl})
    return RawMetric(ca - cl, MetricStatus.OK, None,
                     {"current_assets": ca, "current_liabilities": cl})


def _debt_ebitda(p: FinancialPanel, i: int) -> RawMetric:
    debt = p.get("total_debt", i)
    ebitda, source = p.ebitda(i)
    v, s, r = _safe_div(debt, ebitda)
    return RawMetric(v, s, r, {"total_debt": debt, "ebitda": ebitda},
                     quality="medium" if source == "derived" else "high")


def _net_debt_ebitda(p: FinancialPanel, i: int) -> RawMetric:
    debt = p.get("net_debt", i)
    ebitda, source = p.ebitda(i)
    v, s, r = _safe_div(debt, ebitda)
    if s == MetricStatus.OK and debt is not None and debt < 0:
        r = "Deuda neta negativa: la empresa tiene más caja que deuda financiera."
    return RawMetric(v, s, r, {"net_debt": debt, "ebitda": ebitda},
                     quality="medium" if source == "derived" else "high")


def _liabilities_assets(p: FinancialPanel, i: int) -> RawMetric:
    liab, assets = p.get("total_liabilities", i), p.get("total_assets", i)
    v, s, r = _safe_div(liab, assets)
    return RawMetric(_pct(v), s, r, {"total_liabilities": liab, "total_assets": assets})


def _debt_equity(p: FinancialPanel, i: int) -> RawMetric:
    debt = p.get("total_debt", i)
    equity = p.get("equity_parent", i)
    v, s, r = _safe_div(debt, equity)
    return RawMetric(v, s, r, {"total_debt": debt, "equity_parent": equity})


def _interest_coverage(p: FinancialPanel, i: int) -> RawMetric:
    ebit, interest = p.get("ebit", i), p.get("interest_expense", i)
    v, s, r = _safe_div(ebit, interest)
    if s == MetricStatus.UNDEFINED:
        r = "Gastos financieros nulos o negativos: cobertura no calculable."
    return RawMetric(v, s, r, {"ebit": ebit, "interest_expense": interest})


def _asset_turnover(p: FinancialPanel, i: int) -> RawMetric:
    rev = p.get("revenue", i)
    assets, averaged = _avg(p, "total_assets", i)
    v, s, r = _safe_div(rev, assets)
    return RawMetric(v, s, r, {"revenue": rev, "total_assets": assets},
                     quality="high" if averaged else "medium",
                     quality_notes=() if averaged else ("Se usó activo de cierre (sin período previo).",))


def _inventory_turnover(p: FinancialPanel, i: int) -> RawMetric:
    cogs = p.get("cost_of_revenue", i)
    inv, averaged = _avg(p, "inventory", i)
    v, s, r = _safe_div(cogs, inv)
    return RawMetric(v, s, r, {"cost_of_revenue": cogs, "inventory": inv},
                     quality="high" if averaged else "medium")


def _dso(p: FinancialPanel, i: int) -> RawMetric:
    rev = p.get("revenue", i)
    ar, averaged = _avg(p, "accounts_receivable", i)
    v, s, r = _safe_div(ar, rev)
    return RawMetric(None if v is None else v * 365.0, s, r,
                     {"accounts_receivable": ar, "revenue": rev},
                     quality="high" if averaged else "medium")


def _dpo(p: FinancialPanel, i: int) -> RawMetric:
    cogs = p.get("cost_of_revenue", i)
    ap, averaged = _avg(p, "accounts_payable", i)
    v, s, r = _safe_div(ap, cogs)
    return RawMetric(None if v is None else v * 365.0, s, r,
                     {"accounts_payable": ap, "cost_of_revenue": cogs},
                     quality="high" if averaged else "medium")


RATIOS: tuple[RatioDef, ...] = (
    RatioDef("gross_margin", "Margen bruto", RatioCategory.PROFITABILITY, "%",
             "Utilidad bruta / Ingresos operacionales",
             "Rentabilidad antes de gastos de administración y ventas.",
             _gross_margin, Applicability.NON_FINANCIAL),
    RatioDef("ebitda_margin", "Margen EBITDA", RatioCategory.PROFITABILITY, "%",
             "EBITDA / Ingresos operacionales",
             "Mide la caja operativa antes de impuestos, intereses y capital de trabajo.",
             _ebitda_margin, Applicability.NON_FINANCIAL),
    RatioDef("ebit_margin", "Margen EBIT", RatioCategory.PROFITABILITY, "%",
             "EBIT / Ingresos operacionales",
             "Rentabilidad operacional después de depreciación y amortización.",
             _ebit_margin, Applicability.NON_FINANCIAL),
    RatioDef("net_margin", "Margen neto", RatioCategory.PROFITABILITY, "%",
             "Utilidad neta atribuible / Ingresos operacionales",
             "Rentabilidad final disponible para los accionistas.",
             _net_margin),
    RatioDef("roe", "ROE", RatioCategory.PROFITABILITY, "%",
             "Utilidad neta atribuible / Patrimonio atribuible promedio",
             "Retorno sobre el patrimonio de los controladores.",
             _roe),
    RatioDef("roa", "ROA", RatioCategory.PROFITABILITY, "%",
             "Utilidad neta / Activos totales promedio",
             "Retorno sobre el total de activos.",
             _roa),
    RatioDef("roic", "ROIC", RatioCategory.PROFITABILITY, "%",
             "NOPAT / Capital invertido promedio (deuda + patrimonio - caja)",
             "Retorno sobre el capital invertido, independiente de la estructura de financiamiento.",
             _roic, Applicability.NON_FINANCIAL),
    RatioDef("current_ratio", "Razón corriente", RatioCategory.LIQUIDITY, "x",
             "Activos corrientes / Pasivos corrientes",
             "Capacidad de cubrir obligaciones de corto plazo.",
             _current_ratio, Applicability.NON_FINANCIAL),
    RatioDef("quick_ratio", "Prueba ácida", RatioCategory.LIQUIDITY, "x",
             "(Activos corrientes - Inventarios) / Pasivos corrientes",
             "Liquidez sin depender de la realización de inventarios.",
             _quick_ratio, Applicability.NON_FINANCIAL),
    RatioDef("working_capital", "Capital de trabajo", RatioCategory.LIQUIDITY, "currency",
             "Activos corrientes - Pasivos corrientes",
             "Holgura operacional de corto plazo, en moneda de reporte.",
             _working_capital, Applicability.NON_FINANCIAL),
    RatioDef("debt_ebitda", "Deuda financiera / EBITDA", RatioCategory.LEVERAGE, "x",
             "Deuda financiera total / EBITDA",
             "Años de EBITDA necesarios para pagar la deuda bruta.",
             _debt_ebitda, Applicability.NON_FINANCIAL),
    RatioDef("net_debt_ebitda", "Deuda neta / EBITDA", RatioCategory.LEVERAGE, "x",
             "(Deuda financiera - Caja) / EBITDA",
             "Apalancamiento considerando la posición de caja.",
             _net_debt_ebitda, Applicability.NON_FINANCIAL),
    RatioDef("liabilities_assets", "Pasivos / Activos", RatioCategory.LEVERAGE, "%",
             "Total pasivos / Total activos",
             "Proporción del activo financiada con pasivos.",
             _liabilities_assets),
    RatioDef("debt_equity", "Deuda / Patrimonio", RatioCategory.LEVERAGE, "x",
             "Deuda financiera total / Patrimonio atribuible",
             "Apalancamiento financiero relativo al patrimonio.",
             _debt_equity),
    RatioDef("interest_coverage", "Cobertura de intereses", RatioCategory.LEVERAGE, "x",
             "EBIT / Gastos financieros",
             "Capacidad de cubrir intereses con el resultado operacional.",
             _interest_coverage, Applicability.NON_FINANCIAL),
    RatioDef("asset_turnover", "Rotación de activos", RatioCategory.EFFICIENCY, "x",
             "Ingresos / Activos totales promedio",
             "Eficiencia en el uso del activo para generar ventas.",
             _asset_turnover, Applicability.NON_FINANCIAL),
    RatioDef("inventory_turnover", "Rotación de inventarios", RatioCategory.EFFICIENCY, "x",
             "Costo de ventas / Inventario promedio",
             "Veces que rota el inventario en el período.",
             _inventory_turnover, Applicability.NON_FINANCIAL),
    RatioDef("dso", "Días de cuentas por cobrar", RatioCategory.EFFICIENCY, "días",
             "Cuentas por cobrar promedio / Ingresos × 365",
             "Plazo promedio de cobro a clientes.",
             _dso, Applicability.NON_FINANCIAL),
    RatioDef("dpo", "Días de cuentas por pagar", RatioCategory.EFFICIENCY, "días",
             "Cuentas por pagar promedio / Costo de ventas × 365",
             "Plazo promedio de pago a proveedores.",
             _dpo, Applicability.NON_FINANCIAL),
)

BY_KEY: dict[str, RatioDef] = {r.key: r for r in RATIOS}

_NOT_APPLICABLE_REASON = {
    Applicability.NON_FINANCIAL: (
        "Indicador no aplicable a instituciones financieras: su estructura de "
        "balance y su operación no permiten una lectura comparable."
    ),
    Applicability.FINANCIAL: (
        "Indicador definido para instituciones financieras."
    ),
}


def compute_ratio_series(
    panel: FinancialPanel, keys: list[str] | None = None, years: list[int] | None = None
) -> list[RatioSeries]:
    selected = [BY_KEY[k] for k in keys if k in BY_KEY] if keys else list(RATIOS)
    indices = [i for i in range(len(panel.periods))]
    if years:
        wanted = set(years)
        indices = [i for i in indices if panel.periods[i].fiscal_year in wanted]

    result: list[RatioSeries] = []
    for definition in selected:
        series = RatioSeries(
            key=definition.key, label=definition.label, category=definition.category,
            unit=definition.unit, formula=definition.formula,
            applicability=definition.applicability.value, description=definition.description,
        )
        for idx in indices:
            period = panel.periods[idx]
            if definition.applicability == Applicability.NON_FINANCIAL and panel.is_financial:
                series.values.append(
                    MetricOut(
                        key=definition.key, label=definition.label,
                        category=definition.category, unit=definition.unit,
                        formula=definition.formula, status=MetricStatus.NOT_APPLICABLE,
                        reason=_NOT_APPLICABLE_REASON[Applicability.NON_FINANCIAL],
                        applicability=definition.applicability.value,
                        fiscal_year=period.fiscal_year, fiscal_period=period.fiscal_period,
                        end_date=period.end_date,
                    )
                )
                continue
            raw = definition.fn(panel, idx)
            series.values.append(
                MetricOut(
                    key=definition.key, label=definition.label,
                    category=definition.category, unit=definition.unit,
                    formula=definition.formula, value=raw.value, status=raw.status,
                    reason=raw.reason, applicability=definition.applicability.value,
                    inputs=raw.inputs or {}, fiscal_year=period.fiscal_year,
                    fiscal_period=period.fiscal_period, end_date=period.end_date,
                    quality=raw.quality, quality_notes=list(raw.quality_notes),  # type: ignore[arg-type]
                )
            )
        result.append(series)
    return result


def ratio_catalog() -> list[dict]:
    return [
        {
            "key": r.key, "label": r.label, "category": r.category.value,
            "unit": r.unit, "formula": r.formula, "description": r.description,
            "applicability": r.applicability.value,
        }
        for r in RATIOS
    ]

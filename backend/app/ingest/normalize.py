"""Normalización de estados financieros al modelo canónico.

Reglas no negociables:

* Un dato ausente queda en ``None``; nunca se imputa cero.
* Cada partida derivada conserva la fórmula usada.
* Las validaciones se acumulan y se exponen al usuario; no se silencian.
* CAPEX y dividendos se normalizan a valor absoluto (desembolso).
"""

from __future__ import annotations

from datetime import date
from typing import Callable

from app.domain.enums import DataStatus, IssueLevel, PeriodType, StatementScope
from app.domain.items import ITEMS_BY_STATEMENT, ItemDef
from app.domain.models import Fact, PeriodMeta, ValidationIssue
from app.providers.base import RawPeriod, RawStatements


# ---------------------------------------------------------------------------
# Derivaciones
# ---------------------------------------------------------------------------
def _add(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a + b


def _sub(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def _sub3(a: float | None, b: float | None, c: float | None) -> float | None:
    return None if a is None or b is None or c is None else a - b - c


def _sum_available(*values: float | None) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) if present else None


def _ebitda_value(f: dict[str, float | None]) -> float | None:
    """EBITDA canónico = EBIT + D&A (IS primero; flujo como respaldo)."""
    ebit = f.get("ebit")
    if ebit is None:
        return None
    da = f.get("depreciation_amortization")
    if da is None:
        da = f.get("depreciation_cf")
    if da is None:
        return None
    return ebit + da


DERIVATIONS: dict[str, Callable[[dict[str, float | None]], float | None]] = {
    "gross_profit": lambda f: _sub(f.get("revenue"), f.get("cost_of_revenue")),
    "ebit": lambda f: (
        f.get("ebit")
        if f.get("ebit") is not None
        else _sub(f.get("gross_profit"), f.get("operating_expense"))
    ),
    "ebitda": lambda f: _ebitda_value(f),
    "ebitda_reported": lambda f: _add(f.get("ebit"), f.get("depreciation_amortization")),
    "total_debt": lambda f: _sum_available(f.get("short_term_debt"), f.get("long_term_debt")),
    "net_debt": lambda f: (
        None
        if f.get("total_debt") is None or f.get("cash_and_equivalents") is None
        else f["total_debt"]
        - f["cash_and_equivalents"]
        - (f.get("short_term_investments") or 0.0)
    ),
    "total_equity": lambda f: (
        f.get("total_equity")
        if f.get("total_equity") is not None
        else _sum_available(f.get("equity_parent"), f.get("minority_interest_bs"))
    ),
    "equity_parent": lambda f: (
        f.get("equity_parent")
        if f.get("equity_parent") is not None
        else _sub(f.get("total_equity"), f.get("minority_interest_bs"))
    ),
    "total_liabilities": lambda f: (
        f.get("total_liabilities")
        if f.get("total_liabilities") is not None
        else _sub(f.get("total_assets"), f.get("total_equity"))
    ),
    "free_cash_flow": lambda f: _sub(f.get("operating_cash_flow"), f.get("capex")),
}

DERIVATION_FORMULAS: dict[str, str] = {
    "gross_profit": "Ingresos operacionales - Costo de ventas",
    "ebit": "EBIT reportado; si falta: Utilidad bruta - Gastos operacionales",
    "ebitda": "EBIT + Depreciación y amortización (D&A del estado de resultados o del flujo)",
    "ebitda_reported": "EBIT + Depreciación y amortización (solo si no viene reportado)",
    "total_debt": "Deuda corriente + Deuda no corriente",
    "net_debt": "Deuda total - Caja y equivalentes - Inversiones financieras corrientes",
    "total_equity": "Patrimonio controladora + Participación no controladora",
    "equity_parent": "Patrimonio total - Participación no controladora",
    "total_liabilities": "Total activos - Patrimonio total",
    "free_cash_flow": "Flujo operacional - CAPEX",
}


def _map_labels(raw: RawPeriod) -> dict[str, tuple[float, str]]:
    """Aplica alias en orden de prioridad y devuelve valor + rótulo original."""
    resolved: dict[str, tuple[float, str]] = {}
    for statement_items in ITEMS_BY_STATEMENT.values():
        for item in statement_items:
            for alias in (item.key, *item.aliases):  # la clave interna manda
                if alias in raw.labels and raw.labels[alias] is not None:
                    resolved[item.key] = (float(raw.labels[alias]), alias)
                    break
    return resolved


def normalize_period(
    raw: RawPeriod,
    *,
    ticker: str,
    provider_name: str,
    source_url: str | None,
    retrieved_at: str,
    period_type: PeriodType,
    currency: str | None,
    scope: StatementScope = StatementScope.CONSOLIDATED,
) -> tuple[PeriodMeta, dict[str, dict[str, Fact]], list[ValidationIssue]]:
    issues: list[ValidationIssue] = []
    resolved = _map_labels(raw)

    # Normalización de signos: desembolsos como valores positivos.
    for key in ("capex", "dividends_paid"):
        if key in resolved:
            value, label = resolved[key]
            resolved[key] = (abs(value), label)

    values: dict[str, float | None] = {k: v for k, (v, _) in resolved.items()}

    # Derivar partidas faltantes, en orden de dependencia.
    for key in ("gross_profit", "ebit", "ebitda", "ebitda_reported", "total_debt", "net_debt",
                "total_equity", "equity_parent", "total_liabilities", "free_cash_flow"):
        if values.get(key) is None:
            derived = DERIVATIONS[key](values)
            if derived is not None:
                values[key] = derived
                resolved[key] = (derived, f"[derivado] {key}")

    facts: dict[str, dict[str, Fact]] = {"IS": {}, "BS": {}, "CF": {}}
    for statement, items in ITEMS_BY_STATEMENT.items():
        for item in items:
            value_key = item.key
            if value_key in resolved:
                value, raw_label = resolved[value_key]
                is_derived = raw_label.startswith("[derivado]")
                facts[statement][item.key] = Fact(
                    item=item.key,
                    value=value,
                    unit=item.unit,
                    is_derived=is_derived,
                    formula=DERIVATION_FORMULAS.get(item.key) if is_derived else None,
                    raw_label=None if is_derived else raw_label,
                    source=provider_name,
                )
            else:
                facts[statement][item.key] = Fact(
                    item=item.key, value=None, unit=item.unit, source=provider_name
                )

    period = PeriodMeta(
        ticker=ticker,
        period_type=period_type,
        fiscal_year=raw.fiscal_year,
        fiscal_period=raw.fiscal_period,
        end_date=date.fromisoformat(raw.end_date),
        currency=currency,
        statement_scope=scope,
        source=provider_name,
        source_url=source_url,
        retrieved_at=retrieved_at,
        status=DataStatus.OK,
    )

    issues.extend(validate_period(period, facts))
    if any(i.level == IssueLevel.ERROR for i in issues):
        period.status = DataStatus.PARTIAL
    return period, facts, issues


# ---------------------------------------------------------------------------
# Validaciones de consistencia
# ---------------------------------------------------------------------------
def _get(facts: dict[str, dict[str, Fact]], statement: str, key: str) -> float | None:
    fact = facts.get(statement, {}).get(key)
    return fact.value if fact else None


def validate_period(
    period: PeriodMeta, facts: dict[str, dict[str, Fact]]
) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    ctx = {"ticker": period.ticker, "fiscal_year": period.fiscal_year,
           "fiscal_period": period.fiscal_period}

    def add(code: str, level: IssueLevel, message: str, field: str | None = None,
            expected: float | None = None, observed: float | None = None) -> None:
        issues.append(ValidationIssue(code=code, level=level, message=message,
                                      field=field, expected=expected, observed=observed, **ctx))

    if period.currency not in {"CLP", "USD", "EUR"}:
        add("currency_invalid", IssueLevel.WARNING,
            f"Moneda de presentación no informada o no soportada: {period.currency}.",
            field="currency")

    revenue = _get(facts, "IS", "revenue")
    assets = _get(facts, "BS", "total_assets")
    if revenue is None:
        add("missing_revenue", IssueLevel.ERROR,
            "No se pudo identificar el ingreso operacional del período.", field="revenue")
    elif revenue < 0:
        add("negative_revenue", IssueLevel.ERROR,
            "El ingreso operacional es negativo; revisar la extracción.",
            field="revenue", observed=revenue)

    if assets is None:
        add("missing_total_assets", IssueLevel.ERROR,
            "No se pudo identificar el total de activos.", field="total_assets")

    liabilities = _get(facts, "BS", "total_liabilities")
    equity = _get(facts, "BS", "total_equity")
    if assets and liabilities is not None and equity is not None:
        diff = assets - (liabilities + equity)
        rel = abs(diff) / abs(assets)
        if rel > 0.005:
            add("balance_identity", IssueLevel.WARNING,
                f"Activos ≠ Pasivos + Patrimonio (diferencia {rel:.2%}).",
                field="total_assets", expected=liabilities + equity, observed=assets)

    current = _get(facts, "BS", "current_assets")
    non_current = _get(facts, "BS", "non_current_assets")
    if assets and current is not None and non_current is not None:
        rel = abs((current + non_current) - assets) / abs(assets)
        if rel > 0.01:
            add("asset_split", IssueLevel.WARNING,
                "Activos corrientes + no corrientes no cuadran con el total de activos.",
                field="total_assets", expected=current + non_current, observed=assets)

    ebitda = _get(facts, "IS", "ebitda")
    reported = _get(facts, "IS", "ebitda_reported")
    ebit = _get(facts, "IS", "ebit")
    da = _get(facts, "IS", "depreciation_amortization")
    if reported is not None and ebitda is not None and revenue:
        rel = abs(reported - ebitda) / abs(revenue)
        if rel > 0.02:
            add("ebitda_divergence", IssueLevel.WARNING,
                f"El EBITDA reportado por el proveedor ({reported:,.0f}) difiere del "
                f"EBITDA calculado como EBIT + D&A ({ebitda:,.0f}); diferencia equivalente "
                f"a {rel:.1%} de los ingresos. El análisis usa la medida calculada.",
                field="ebitda_reported", expected=ebitda, observed=reported)

    if ebit is not None and ebitda is not None and ebitda < ebit:
        add("ebitda_below_ebit", IssueLevel.WARNING,
            "El EBITDA calculado es menor que el EBIT, lo que implica D&A negativa: "
            "revisar la extracción de depreciación.",
            field="ebitda", observed=ebitda)

    ocf = _get(facts, "CF", "operating_cash_flow")
    capex = _get(facts, "CF", "capex")
    if ocf is None and capex is None:
        add("missing_cashflow", IssueLevel.WARNING,
            "El período no contiene flujo operacional ni CAPEX.", field="operating_cash_flow")

    if capex is not None and capex < 0:
        add("capex_sign", IssueLevel.INFO,
            "CAPEX venía con signo negativo y fue normalizado a valor absoluto.",
            field="capex")

    return issues


def duplicate_end_dates(periods: list[PeriodMeta]) -> list[ValidationIssue]:
    """Detecta dos períodos con la misma fecha de cierre y tipo."""
    issues: list[ValidationIssue] = []
    seen: dict[tuple[str, str], int] = {}
    for p in periods:
        key = (p.period_type.value, p.end_date.isoformat())
        if key in seen:
            issues.append(
                ValidationIssue(
                    code="duplicate_period", level=IssueLevel.ERROR,
                    message=f"Período duplicado para {p.end_date.isoformat()}.",
                    ticker=p.ticker, fiscal_year=p.fiscal_year,
                    fiscal_period=p.fiscal_period,
                )
            )
        seen[key] = seen.get(key, 0) + 1
    return issues

"""Crecimiento: variaciones anuales y CAGR.

El CAGR solo se calcula con valores inicial y final estrictamente positivos. Si
el valor inicial es cero o negativo, el resultado no es interpretable y se
devuelve ``None`` con motivo, en lugar de un número engañoso.
"""

from __future__ import annotations

from app.analytics.panel import FinancialPanel
from app.domain.enums import MetricStatus
from app.domain.models import CagrBlock, GrowthBlock

_GROWTH_ITEMS = (
    ("revenue", "revenue_growth"),
    ("ebitda", "ebitda_growth"),
    ("net_income", "net_income_growth"),
)


def _value(panel: FinancialPanel, item: str, idx: int) -> float | None:
    return panel.ebitda(idx)[0] if item == "ebitda" else panel.get(item, idx)


def _growth(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous) * 100.0


def growth_blocks(panel: FinancialPanel) -> list[GrowthBlock]:
    blocks: list[GrowthBlock] = []
    for idx, period in enumerate(panel.periods):
        block = GrowthBlock(fiscal_year=period.fiscal_year)
        if idx == 0:
            blocks.append(block)
            continue
        for item, field_name in _GROWTH_ITEMS:
            value = _value(panel, item, idx)
            previous = _value(panel, item, idx - 1)
            setattr(block, field_name, _growth(value, previous))
        blocks.append(block)
    return blocks


def cagr(panel: FinancialPanel, item: str, years: int) -> CagrBlock:
    block = CagrBlock(metric=item, years=years)
    if len(panel.periods) < years + 1:
        block.status = MetricStatus.INSUFFICIENT_DATA
        block.reason = f"Se requieren {years + 1} períodos anuales y hay {len(panel.periods)}."
        return block

    end_idx = len(panel.periods) - 1
    start_idx = end_idx - years
    start = _value(panel, item, start_idx)
    end = _value(panel, item, end_idx)
    block.start_year = panel.periods[start_idx].fiscal_year
    block.end_year = panel.periods[end_idx].fiscal_year
    block.start_value = start
    block.end_value = end

    if start is None or end is None:
        block.status = MetricStatus.INSUFFICIENT_DATA
        block.reason = "Falta el valor inicial o final de la serie."
        return block
    if start <= 0 or end <= 0:
        block.status = MetricStatus.UNDEFINED
        block.reason = (
            "El CAGR solo es interpretable con valores inicial y final positivos; "
            "la serie contiene valores cero o negativos."
        )
        return block

    block.cagr = ((end / start) ** (1.0 / years) - 1.0) * 100.0
    return block


def cagr_set(panel: FinancialPanel) -> list[CagrBlock]:
    out: list[CagrBlock] = []
    for item in ("revenue", "ebitda", "net_income"):
        for horizon in (3, 5):
            out.append(cagr(panel, item, horizon))
    return out

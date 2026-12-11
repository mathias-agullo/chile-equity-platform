"""Pruebas de crecimiento y CAGR."""

from __future__ import annotations

import pytest

from app.analytics.growth import cagr, growth_blocks
from app.domain.enums import MetricStatus


def test_yoy_growth(panel):
    blocks = growth_blocks(panel)
    # 2022 vs 2021: 1100 / 1000 - 1 = 10%
    assert blocks[1].revenue_growth == pytest.approx(10.0)
    assert blocks[0].revenue_growth is None


def test_cagr_3_years(panel):
    block = cagr(panel, "revenue", 3)
    scale = (1400 / 1100) ** (1 / 3) - 1
    assert block.cagr == pytest.approx(scale * 100)
    assert block.status == MetricStatus.OK


def test_cagr_insufficient_history(panel):
    block = cagr(panel, "revenue", 9)
    assert block.cagr is None
    assert block.status == MetricStatus.INSUFFICIENT_DATA


def test_cagr_with_negative_start_is_undefined(panel):
    panel.frame.at["net_income", panel.periods[0].id] = -50.0
    block = cagr(panel, "net_income", 4)
    assert block.cagr is None
    assert block.status == MetricStatus.UNDEFINED
    assert "positivos" in (block.reason or "")

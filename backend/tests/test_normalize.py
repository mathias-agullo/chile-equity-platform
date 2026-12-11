"""Pruebas de normalización y validación de datos."""

from __future__ import annotations

import pytest

from app.domain.enums import IssueLevel, PeriodType
from app.ingest.normalize import normalize_period, validate_period
from app.providers.base import RawPeriod


def raw(labels: dict, **kwargs) -> RawPeriod:
    defaults = dict(end_date="2024-12-31", fiscal_year=2024, fiscal_period="FY",
                    currency="CLP", labels=labels)
    defaults.update(kwargs)
    return RawPeriod(**defaults)


def normalize(labels: dict):
    return normalize_period(
        raw(labels), ticker="TEST.SN", provider_name="test", source_url="https://example.com",
        retrieved_at="2025-01-01T00:00:00Z", period_type=PeriodType.ANNUAL, currency="CLP",
    )


def test_maps_provider_labels_to_canonical_items():
    period, facts, issues = normalize({
        "Operating Revenue": 1000.0,
        "Cost Of Revenue": 600.0,
        "Operating Income": 250.0,
        "Reconciled Depreciation": 50.0,
        "Net Income": 180.0,
    })
    assert facts["IS"]["revenue"].value == 1000.0
    assert facts["IS"]["ebit"].value == 250.0
    assert facts["IS"]["ebitda"].value == 300.0
    assert facts["IS"]["gross_profit"].value == 400.0


def test_missing_item_stays_none():
    _, facts, _ = normalize({"Operating Revenue": 1000.0})
    assert "inventory" not in facts["IS"]
    assert facts["BS"]["inventory"].value is None
    assert facts["BS"]["inventory"].is_derived is False


def test_capex_is_normalized_to_positive():
    _, facts, _ = normalize({
        "Operating Revenue": 1000.0,
        "Capital Expenditure": -150.0,
        "Operating Cash Flow": 300.0,
    })
    assert facts["CF"]["capex"].value == 150.0
    assert facts["CF"]["free_cash_flow"].value == 150.0


def test_legacy_aliases_supported():
    _, facts, _ = normalize({
        "Total Revenue": 900.0,
        "Gross Profit": 300.0,
    })
    assert facts["IS"]["revenue"].value == 900.0


def test_derived_items_have_formula():
    _, facts, _ = normalize({"Operating Revenue": 1000.0, "Cost Of Revenue": 600.0})
    gross = facts["IS"]["gross_profit"]
    assert gross.is_derived is True
    assert gross.formula


def test_validation_flags_balance_mismatch():
    period, facts, issues = normalize({
        "Operating Revenue": 1000.0,
        "Total Assets": 2000.0,
        "Total Liabilities Net Minority Interest": 900.0,
        "Stockholders Equity": 900.0,
    })
    codes = {i.code for i in issues}
    assert "balance_identity" in codes


def test_validation_flags_missing_revenue():
    _, _, issues = normalize({"Total Assets": 1000.0})
    assert any(i.code == "missing_revenue" and i.level == IssueLevel.ERROR for i in issues)


def test_validation_flags_ebitda_divergence():
    _, _, issues = normalize({
        "Operating Revenue": 1000.0,
        "Operating Income": 250.0,
        "Reconciled Depreciation": 50.0,
        "Normalized EBITDA": 100.0,  # muy por debajo de 300
    })
    assert any(i.code == "ebitda_divergence" for i in issues)


def test_balance_identity_uses_derived_totals():
    _, facts, _ = normalize({
        "Operating Revenue": 1000.0,
        "Total Assets": 1000.0,
        "Current Assets": 400.0,
        "Total Non Current Assets": 600.0,
        "Total Liabilities Net Minority Interest": 600.0,
        "Stockholders Equity": 400.0,
    })
    assert facts["BS"]["total_equity"].value == 400.0

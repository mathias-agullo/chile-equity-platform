"""Modelos de dominio compartidos por la API, los cálculos y los reportes."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.enums import (
    DataStatus,
    IssueLevel,
    MetricStatus,
    PeriodType,
    RatioCategory,
    StatementScope,
)


class Company(BaseModel):
    ticker: str
    name: str
    legal_name: str
    rut: str | None = None
    rut_verified: bool = False
    rut_source: str | None = None
    sector: str
    industry: str
    industry_group: str
    exchange: str
    reporting_currency: str
    website: str
    is_financial: bool = False
    description: str = ""
    notes: list[str] = Field(default_factory=list)
    # Cobertura real observada en la base de datos
    periods_available: int = 0
    first_period: str | None = None
    last_period: str | None = None
    last_ingest: str | None = None
    data_status: DataStatus = DataStatus.PARTIAL


class PeriodMeta(BaseModel):
    id: int | None = None
    ticker: str
    period_type: PeriodType
    fiscal_year: int
    fiscal_period: str
    end_date: date
    currency: str | None = None
    statement_scope: StatementScope = StatementScope.CONSOLIDATED
    source: str
    source_url: str | None = None
    retrieved_at: str | None = None
    status: DataStatus = DataStatus.OK

    @property
    def label(self) -> str:
        return f"{self.fiscal_year} {self.fiscal_period}"


class Fact(BaseModel):
    item: str
    value: float | None = None
    unit: str = "currency"
    is_derived: bool = False
    formula: str | None = None
    raw_label: str | None = None
    source: str | None = None


class PeriodData(BaseModel):
    period: PeriodMeta
    facts: dict[str, dict[str, Fact]] = Field(default_factory=dict)


class StatementColumn(BaseModel):
    period_id: int
    label: str
    fiscal_year: int
    fiscal_period: str
    end_date: date
    currency: str | None = None


class StatementRowOut(BaseModel):
    item: str
    label: str
    unit: str
    values: dict[int, float | None]
    is_derived: bool = False
    formula: str | None = None
    source_labels: dict[int, str | None] = Field(default_factory=dict)


class StatementTable(BaseModel):
    ticker: str
    statement: str
    period_type: PeriodType
    currency: str | None = None
    columns: list[StatementColumn]
    rows: list[StatementRowOut]
    notes: list[str] = Field(default_factory=list)


class MetricOut(BaseModel):
    key: str
    label: str
    category: RatioCategory
    unit: str
    formula: str
    value: float | None = None
    status: MetricStatus = MetricStatus.OK
    reason: str | None = None
    applicability: str = "all"
    inputs: dict[str, float | None] = Field(default_factory=dict)
    fiscal_year: int | None = None
    fiscal_period: str | None = None
    end_date: date | None = None
    quality: Literal["high", "medium", "low"] = "high"
    quality_notes: list[str] = Field(default_factory=list)


class RatioSeries(BaseModel):
    key: str
    label: str
    category: RatioCategory
    unit: str
    formula: str
    applicability: str = "all"
    description: str | None = None
    values: list[MetricOut] = Field(default_factory=list)


class GrowthBlock(BaseModel):
    fiscal_year: int
    revenue_growth: float | None = None
    ebitda_growth: float | None = None
    net_income_growth: float | None = None


class CagrBlock(BaseModel):
    metric: str
    years: int
    start_year: int | None = None
    end_year: int | None = None
    start_value: float | None = None
    end_value: float | None = None
    cagr: float | None = None
    status: MetricStatus = MetricStatus.OK
    reason: str | None = None


class ValidationIssue(BaseModel):
    code: str
    level: IssueLevel
    message: str
    ticker: str | None = None
    fiscal_year: int | None = None
    fiscal_period: str | None = None
    field: str | None = None
    expected: float | None = None
    observed: float | None = None


class DataQualityReport(BaseModel):
    ticker: str
    checked_at: str
    periods_checked: int
    issues: list[ValidationIssue] = Field(default_factory=list)
    score: float | None = None
    summary: dict[str, int] = Field(default_factory=dict)


class AssumptionKind(str):
    OBSERVED = "observed"
    COMPUTED = "computed"
    DEFAULT = "assumption_default"
    USER = "user_input"


class Assumption(BaseModel):
    """Valor con procedencia explícita.

    ``kind`` distingue dato observado, cálculo determinístico, supuesto por
    defecto y valor ingresado por el usuario. Nunca se presentan como
    equivalentes.
    """

    value: float | None = None
    unit: str = "ratio"
    kind: Literal["observed", "computed", "assumption_default", "user_input", "manual_assumption"] = "assumption_default"
    source: str | None = None
    as_of: date | None = None
    rationale: str | None = None
    currency: str | None = None
    nominal: bool | None = None
    term: str | None = None


class MarketSnapshot(BaseModel):
    ticker: str
    as_of: date | None = None
    price: float | None = None
    currency: str | None = None
    market_cap: float | None = None
    market_cap_note: str | None = None
    shares_outstanding: float | None = None
    week52_high: float | None = None
    week52_low: float | None = None
    volume_avg_30d: float | None = None
    beta: float | None = None
    beta_benchmark: str | None = None
    beta_note: str | None = None
    beta_r_squared: float | None = None
    beta_observations: int | None = None
    beta_start: str | None = None
    beta_end: str | None = None
    beta_frequency: str | None = None
    dividend_yield: float | None = None
    source: str | None = None
    source_url: str | None = None
    retrieved_at: str | None = None
    stale_days: int | None = None


class ReturnStats(BaseModel):
    window: str
    days: int
    total_return: float | None = None
    annualized_return: float | None = None
    annualized_volatility: float | None = None
    max_drawdown: float | None = None
    sharpe: float | None = None
    observations: int = 0


class MultipleOut(BaseModel):
    key: str
    label: str
    value: float | None = None
    basis: Literal["current", "historical", "projected"] = "current"
    inputs: dict[str, float | None] = Field(default_factory=dict)
    status: MetricStatus = MetricStatus.OK
    reason: str | None = None


class ValuationSummary(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    model: str
    supported: bool
    reason: str | None = None
    enterprise_value: float | None = None
    equity_value: float | None = None
    value_per_share: float | None = None
    currency: str | None = None
    current_price: float | None = None
    upside: float | None = None

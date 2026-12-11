"""Enumeraciones compartidas por dominio, analítica y API."""

from __future__ import annotations

from enum import Enum


class PeriodType(str, Enum):
    ANNUAL = "annual"
    QUARTERLY = "quarterly"


class StatementScope(str, Enum):
    CONSOLIDATED = "consolidated"
    INDIVIDUAL = "individual"


class Statement(str, Enum):
    INCOME = "IS"
    BALANCE = "BS"
    CASHFLOW = "CF"


class Frequency(str, Enum):
    ANNUAL = "annual"
    QUARTERLY = "quarterly"


class DataStatus(str, Enum):
    OK = "ok"
    PARTIAL = "partial"
    FAILED = "failed"


class IssueLevel(str, Enum):
    ERROR = "error"
    WARNING = "warning"
    INFO = "info"


class RatioCategory(str, Enum):
    PROFITABILITY = "profitability"
    LIQUIDITY = "liquidity"
    LEVERAGE = "leverage"
    EFFICIENCY = "efficiency"
    GROWTH = "growth"


class Applicability(str, Enum):
    ALL = "all"
    NON_FINANCIAL = "non_financial"
    FINANCIAL = "financial"


class MetricStatus(str, Enum):
    OK = "ok"
    NOT_APPLICABLE = "not_applicable"
    INSUFFICIENT_DATA = "insufficient_data"
    UNDEFINED = "undefined"  # denominador cero / negativo no interpretable


class ValuationModel(str, Enum):
    DCF_FCFF = "dcf_fcff"
    MULTIPLES = "multiples"
    DDM = "ddm"  # no implementado: reservado para instituciones financieras


class Scenario(str, Enum):
    PESSIMISTIC = "pessimistic"
    BASE = "base"
    OPTIMISTIC = "optimistic"

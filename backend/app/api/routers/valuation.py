"""Router de valorización: DCF, WACC, sensibilidad, escenarios y múltiplos."""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_conn, require_ticker
from app.domain.models import Assumption, MultipleOut
from app.storage import repository as repo
from app.valuation import service
from app.valuation.bank import BankResult, value_bank
from app.valuation.dcf import DCFResult
from app.valuation.sensitivity import SensitivityMatrix, ScenarioSet

router = APIRouter(tags=["valorización"])


class OverridePayload(BaseModel):
    dcf: dict[str, float | str | None] = Field(default_factory=dict)
    wacc: dict[str, float | None] = Field(default_factory=dict)
    save: bool = False


class WaccOut(BaseModel):
    cost_of_equity: float | None = None
    after_tax_cost_of_debt: float | None = None
    wacc: float | None = None
    components: dict[str, float | None] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class DcfResponse(BaseModel):
    ticker: str
    supported: bool
    reason: str | None = None
    short_reason: str | None = None
    result: DCFResult | None = None
    wacc: WaccOut | None = None
    warnings: list[str] = Field(default_factory=list)


class DefaultsResponse(BaseModel):
    ticker: str
    supported: bool
    reason: str | None = None
    currency: str | None = None
    assumptions: dict[str, Assumption] = Field(default_factory=dict)
    wacc_parameters: dict[str, Assumption] = Field(default_factory=dict)
    wacc: WaccOut | None = None
    current_price: float | None = None
    warnings: list[str] = Field(default_factory=list)


@router.get("/companies/{ticker}/valuation/bank", response_model=BankResult)
def get_bank_valuation(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> BankResult:
    return value_bank(conn, require_ticker(ticker, conn))


@router.get("/companies/{ticker}/valuation/defaults", response_model=DefaultsResponse)
def get_defaults(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> DefaultsResponse:
    resolved = require_ticker(ticker, conn)
    try:
        inputs, wacc_inputs, wacc_result, warnings = service.build_default_inputs(conn, resolved)
    except service.ValuationUnsupported as exc:
        return DefaultsResponse(ticker=resolved, supported=False, reason=exc.reason)
    price = service._price_in_currency(conn, resolved, inputs.currency)
    return DefaultsResponse(
        ticker=resolved, supported=True, currency=inputs.currency,
        assumptions=inputs.assumptions,
        wacc_parameters=wacc_inputs.as_dict(),
        wacc=WaccOut(**wacc_result.__dict__), current_price=price, warnings=warnings,
    )


@router.post("/companies/{ticker}/valuation/dcf", response_model=DcfResponse)
def run_dcf_endpoint(
    ticker: str, payload: OverridePayload, conn: sqlite3.Connection = Depends(get_conn)
) -> DcfResponse:
    resolved = require_ticker(ticker, conn)
    try:
        result, wacc_result, warnings = service.value_ticker(
            conn, resolved, payload.dcf, payload.wacc, save=payload.save
        )
    except service.ValuationUnsupported as exc:
        return DcfResponse(ticker=resolved, supported=False, reason=exc.reason,
                           short_reason=exc.short)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return DcfResponse(ticker=resolved, supported=True, result=result,
                       wacc=WaccOut(**wacc_result.__dict__), warnings=warnings)


@router.post("/companies/{ticker}/valuation/sensitivity")
def sensitivity_endpoint(
    ticker: str,
    payload: OverridePayload,
    matrix: str = "wacc_g",
    conn: sqlite3.Connection = Depends(get_conn),
) -> dict:
    resolved = require_ticker(ticker, conn)
    try:
        matrices: list[SensitivityMatrix] = service.sensitivity_for(
            conn, resolved, payload.dcf, payload.wacc, matrix=matrix
        )
    except service.ValuationUnsupported as exc:
        return {"ticker": resolved, "supported": False, "reason": exc.reason, "matrices": []}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "ticker": resolved, "supported": True,
        "matrices": [m.model_dump(mode="json") for m in matrices],
    }


@router.post("/companies/{ticker}/valuation/scenarios", response_model=ScenarioSet)
def scenarios_endpoint(
    ticker: str, payload: OverridePayload, conn: sqlite3.Connection = Depends(get_conn)
) -> ScenarioSet:
    resolved = require_ticker(ticker, conn)
    try:
        return service.scenario_set(conn, resolved, payload.dcf, payload.wacc)
    except service.ValuationUnsupported as exc:
        raise HTTPException(status_code=422, detail=exc.reason) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/companies/{ticker}/valuation/multiples")
def multiples_endpoint(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> dict:
    resolved = require_ticker(ticker, conn)
    multiples, inputs, notes = service.multiples_for(conn, resolved)
    return {
        "ticker": resolved,
        "multiples": [m.model_dump(mode="json") for m in multiples],
        "inputs": inputs,
        "notes": notes,
        "methodology": (
            "Múltiplos corrientes: capitalización bursátil del último cierre sobre "
            "utilidad/patrimonio del último ejercicio, y EV (capitalización + deuda neta "
            "+ minoritarios) sobre EBITDA/EBIT. No son múltiplos proyectados."
        ),
    }


@router.get("/companies/{ticker}/valuation/history")
def valuation_history(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> list[dict]:
    resolved = require_ticker(ticker, conn)
    return repo.list_valuations(conn, resolved)

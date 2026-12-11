"""Router de informes y exportaciones."""

from __future__ import annotations

import sqlite3
from urllib.parse import quote

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from app.api.deps import get_conn, require_ticker
from app.reporting.excel import build_excel
from app.reporting.pdf import build_pdf
from app.reporting.report import Report, build_report, report_to_markdown

router = APIRouter(tags=["informes"])


@router.get("/companies/{ticker}/report", response_model=Report)
def get_report(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> Report:
    resolved = require_ticker(ticker, conn)
    return build_report(conn, resolved)


@router.get("/companies/{ticker}/report/pdf")
def download_pdf(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> Response:
    resolved = require_ticker(ticker, conn)
    report = build_report(conn, resolved)
    content = build_pdf(conn, resolved, report)
    filename = f"{report.company_name.replace(' ', '_')}_{resolved}.pdf"
    return Response(
        content=content, media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/companies/{ticker}/report/excel")
def download_excel(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> Response:
    resolved = require_ticker(ticker, conn)
    report = build_report(conn, resolved)
    content = build_excel(conn, resolved, report)
    filename = f"{report.company_name.replace(' ', '_')}_{resolved}.xlsx"
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/companies/{ticker}/report/markdown")
def download_markdown(ticker: str, conn: sqlite3.Connection = Depends(get_conn)) -> Response:
    resolved = require_ticker(ticker, conn)
    report = build_report(conn, resolved)
    markdown = report_to_markdown(report)
    return Response(content=markdown, media_type="text/markdown; charset=utf-8")

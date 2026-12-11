"""ExportaciÃ³n a Excel (.xlsx) con openpyxl."""

from __future__ import annotations

import io
import sqlite3

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from app.analytics.comparables import build_comparison
from app.analytics.panel import load_panel
from app.analytics.quality import quality_report
from app.analytics.ratios import compute_ratio_series
from app.domain.catalog import BY_TICKER
from app.domain.items import ITEMS_BY_STATEMENT
from app.reporting.report import Report
from app.valuation import service as valuation_service

HEADER_FILL = PatternFill("solid", fgColor="1B2A41")
HEADER_FONT = Font(color="FFFFFF", bold=True, size=10)
TITLE_FONT = Font(bold=True, size=14, color="1B2A41")
SUB_FONT = Font(italic=True, size=9, color="666666")
THIN = Side(style="thin", color="D9D9D9")
BORDER = Border(bottom=THIN)


def _setup_sheet(ws, title: str, width: int = 8) -> int:
    ws["A1"] = title
    ws["A1"].font = TITLE_FONT
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=width)
    for col in range(1, width + 1):
        ws.column_dimensions[get_column_letter(col)].width = 22 if col > 1 else 38
    return 3


def _write_table(ws, row: int, columns: list[str], rows: list[list], number_format: str | None = None) -> int:
    for ci, label in enumerate(columns, start=1):
        cell = ws.cell(row=row, column=ci, value=label)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", wrap_text=True)
    ws.freeze_panes = ws.cell(row=row + 1, column=2)
    for ri, values in enumerate(rows, start=row + 1):
        for ci, value in enumerate(values, start=1):
            cell = ws.cell(row=ri, column=ci, value=value)
            cell.border = BORDER
            if ci > 1 and isinstance(value, (int, float)) and number_format:
                cell.number_format = number_format
    return row + len(rows) + 2


def build_excel(conn: sqlite3.Connection, ticker: str, report: Report | None = None) -> bytes:
    seed = BY_TICKER.get(ticker)
    panel = load_panel(conn, ticker, "annual")
    wb = Workbook()

    ws = wb.active
    ws.title = "Portada"
    ws["A1"] = seed.legal_name if seed else ticker
    ws["A1"].font = Font(bold=True, size=18, color="1B2A41")
    ws["A2"] = f"{ticker} Â· {seed.industry if seed else ''}"
    ws["A2"].font = SUB_FONT
    ws["A4"] = "Generado"
    ws["B4"] = report.generated_at if report else ""
    ws["A5"] = "Moneda de reporte"
    ws["B5"] = panel.currency or "n/d"
    ws["A6"] = "PerÃ­odos disponibles"
    ws["B6"] = len(panel.periods)
    ws["A8"] = "Aviso"
    ws["A8"].font = Font(bold=True)
    ws["A9"] = (
        "Documento generado con datos pÃºblicos. Los supuestos son editables. "
        "No constituye asesorÃ­a financiera ni recomendaciÃ³n de inversiÃ³n."
    )
    ws["A9"].alignment = Alignment(wrap_text=True)
    ws.merge_cells("A9:F9")
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 40

    for statement, items in ITEMS_BY_STATEMENT.items():
        ws = wb.create_sheet(f"EEFF {statement}")
        columns = ["Partida", *[f"{p.fiscal_year} {p.fiscal_period}" for p in panel.periods]]
        rows = []
        for item in items:
            values = [panel.get(item.key, i) for i in range(len(panel.periods))]
            if all(v is None for v in values):
                continue
            rows.append([item.label, *values])
        _write_table(ws, _setup_sheet(ws, f"Estado {statement} â€” {panel.currency or ''}"),
                     columns, rows, "#,##0")

    ws = wb.create_sheet("Indicadores")
    row = _setup_sheet(ws, "Indicadores financieros", width=10)
    series = compute_ratio_series(panel)
    columns = ["Indicador", "FÃ³rmula", *[str(p.fiscal_year) for p in panel.periods]]
    rows = []
    for s in series:
        values = []
        for metric in s.values:
            values.append(metric.value)
        if all(v is None for v in values):
            continue
        rows.append([s.label, s.formula, *values])
    _write_table(ws, row, columns, rows, "#,##0.00")

    ws = wb.create_sheet("Calidad de datos")
    quality = quality_report(conn, ticker)
    row = _setup_sheet(ws, f"Calidad de datos â€” score {quality.score}", width=6)
    rows = [[i.level.value, i.code, i.message, i.fiscal_year or ""] for i in quality.issues]
    _write_table(ws, row, ["Nivel", "CÃ³digo", "ObservaciÃ³n", "PerÃ­odo"], rows)

    if not panel.is_financial:
        try:
            dcf, wacc, _ = valuation_service.value_ticker(conn, ticker)
        except Exception:  # noqa: BLE001
            dcf = None
            wacc = None
        if dcf:
            ws = wb.create_sheet("ValorizaciÃ³n")
            row = _setup_sheet(ws, "DCF / FCFF", width=10)
            ws.cell(row=row, column=1, value="Resultado").font = Font(bold=True, size=12)
            row += 1
            summary = [
                ("Enterprise value", dcf.enterprise_value),
                ("Deuda neta", dcf.net_debt),
                ("Minoritarios", dcf.minority_interest),
                ("Equity value", dcf.equity_value),
                ("Acciones", dcf.shares_outstanding),
                ("Valor por acciÃ³n", dcf.value_per_share),
                ("Precio actual", dcf.current_price),
                ("Potencial", dcf.upside),
                ("WACC", dcf.terminal.wacc),
                ("g perpetuo", dcf.terminal.growth),
            ]
            for label, value in summary:
                ws.cell(row=row, column=1, value=label)
                cell = ws.cell(row=row, column=2, value=value)
                if label in ("Potencial", "WACC", "g perpetuo") and value is not None:
                    cell.number_format = "0.00%"
                else:
                    cell.number_format = "#,##0.00"
                row += 1
            row += 1
            ws.cell(row=row, column=1, value="Supuestos").font = Font(bold=True, size=12)
            row += 1
            for key, a in dcf.assumptions.items():
                ws.cell(row=row, column=1, value=key)
                ws.cell(row=row, column=2, value=a.value)
                ws.cell(row=row, column=3, value=a.kind)
                ws.cell(row=row, column=4, value=a.source or "")
                ws.cell(row=row, column=5, value=a.rationale or "")
                row += 1
            row += 1
            columns = ["AÃ±o", "Ingresos", "EBITDA", "EBIT", "NOPAT", "CAPEX", "Î”CT", "FCFF", "VP FCFF"]
            rows = [[r.year, r.revenue, r.ebitda, r.ebit, r.nopat, r.capex,
                     r.delta_nwc, r.fcff, r.pv_fcff] for r in dcf.projections]
            _write_table(ws, row, columns, rows, "#,##0")

            ws2 = wb.create_sheet("Sensibilidad")
            matrices = valuation_service.sensitivity_for(conn, ticker, matrix="all")
            r0 = _setup_sheet(ws2, "Sensibilidad del valor por acciÃ³n", width=8)
            for matrix in matrices:
                ws2.cell(row=r0, column=1,
                         value=f"{matrix.row_label} (filas) vs {matrix.col_label} (columnas)").font = Font(bold=True)
                r0 += 1
                columns = ["", *[f"{v:.2%}" for v in matrix.col_values]]
                rows = []
                for rv, rowvals in zip(matrix.row_values, matrix.values):
                    rows.append([f"{rv:.2%}", *rowvals])
                r0 = _write_table(ws2, r0, columns, rows, "#,##0.00")

    try:
        comps = build_comparison(conn, ticker)
        ws = wb.create_sheet("Comparables")
        row = _setup_sheet(ws, "Comparables sectoriales", width=9)
        columns = ["Empresa", "Crec. ingresos %", "Margen EBITDA %", "ROE %",
                   "Deuda neta/EBITDA", "P/E", "EV/EBITDA"]
        rows = [[r.name, r.revenue_growth, r.ebitda_margin, r.roe,
                 r.net_debt_ebitda, r.pe, r.ev_ebitda] for r in comps.rows]
        _write_table(ws, row, columns, rows, "#,##0.00")
    except Exception:  # noqa: BLE001
        pass

    ws = wb.create_sheet("Fuentes")
    _setup_sheet(ws, "Fuentes y trazabilidad", width=4)
    sources = [
        ["Yahoo Finance", "Precios, estados financieros complementarios", f"https://finance.yahoo.com/quote/{ticker}"],
        ["mindicador.cl", "Indicadores macroecONÃ“MICOS (agregador)", "https://mindicador.cl"],
        ["CMF", "Fuente oficial de referencia (no conectada por API key)", "https://www.cmfchile.cl"],
    ]
    _write_table(ws, 3, ["Fuente", "Uso", "URL"], sources)

    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()

"""Exportación a PDF con ReportLab."""

from __future__ import annotations

import io
import sqlite3

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.reporting.report import Report, build_report

NAVY = colors.HexColor("#1B2A41")
ACCENT = colors.HexColor("#B08D57")
GREY = colors.HexColor("#6B7280")
LIGHT = colors.HexColor("#F3F4F6")


def _styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("TitleX", parent=base["Title"], fontName="Helvetica-Bold",
                                fontSize=22, textColor=NAVY, spaceAfter=6),
        "subtitle": ParagraphStyle("SubX", parent=base["Normal"], fontName="Helvetica",
                                   fontSize=11, textColor=GREY, spaceAfter=18),
        "h2": ParagraphStyle("H2X", parent=base["Heading2"], fontName="Helvetica-Bold",
                             fontSize=13, textColor=NAVY, spaceBefore=14, spaceAfter=6),
        "body": ParagraphStyle("BodyX", parent=base["BodyText"], fontName="Helvetica",
                               fontSize=9, leading=13, spaceAfter=5),
        "small": ParagraphStyle("SmallX", parent=base["BodyText"], fontName="Helvetica",
                                fontSize=7.5, leading=10, textColor=GREY),
        "cell": ParagraphStyle("CellX", fontName="Helvetica", fontSize=7.5, leading=9),
        "cellb": ParagraphStyle("CellBX", fontName="Helvetica-Bold", fontSize=7.5, leading=9),
    }


def _table(block: dict, width: float, styles) -> Table | None:
    columns = block.get("columns") or []
    rows = block.get("rows") or []
    if not columns or not rows:
        return None
    data = [[Paragraph(str(c), styles["cellb"]) for c in columns]]
    for row in rows:
        data.append([Paragraph(str(c), styles["cell"]) for c in row])
    col_width = width / max(len(columns), 1)
    table = Table(data, colWidths=[col_width] * len(columns), repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFAFA")]),
    ]))
    return table


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(GREY)
    canvas.drawString(18 * mm, 10 * mm, "Plataforma de Análisis Financiero · Chile")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Página {doc.page}")
    canvas.setStrokeColor(ACCENT)
    canvas.setLineWidth(0.6)
    canvas.line(18 * mm, 14 * mm, A4[0] - 18 * mm, 14 * mm)
    canvas.restoreState()


def build_pdf(conn: sqlite3.Connection, ticker: str, report: Report | None = None) -> bytes:
    report = report or build_report(conn, ticker)
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
        topMargin=18 * mm, bottomMargin=20 * mm,
        title=f"{report.company_name} ({report.ticker})", author="Plataforma de Análisis Financiero",
    )
    styles = _styles()
    width = A4[0] - 36 * mm
    story = [
        Paragraph(report.company_name, styles["title"]),
        Paragraph(f"{report.ticker} · {report.generated_at[:10]} · Moneda {report.currency or 'n/d'}",
                  styles["subtitle"]),
        Paragraph(report.disclaimer, styles["small"]),
        Spacer(1, 8),
    ]

    for section in report.sections:
        story.append(Paragraph(section.title, styles["h2"]))
        for block in section.blocks:
            if block.text:
                prefix = {
                    "fact": "<b>Dato.</b> ",
                    "calculation": "<b>Cálculo.</b> ",
                    "assumption": "<b>Supuesto.</b> ",
                    "analysis": "<i>Análisis.</i> ",
                    "warning": "<b>Advertencia.</b> ",
                }.get(block.kind, "")
                story.append(Paragraph(prefix + _escape(block.text), styles["body"]))
            for item in block.items:
                story.append(Paragraph("• " + _escape(item), styles["body"]))
            if block.table:
                table = _table(block.table, width, styles)
                if table is not None:
                    story.append(Spacer(1, 4))
                    story.append(table)
                    story.append(Spacer(1, 8))

    story.append(PageBreak())
    story.append(Paragraph("Fuentes", styles["h2"]))
    for source in report.sources:
        story.append(Paragraph(
            f"<b>{_escape(source['name'])}</b> — {_escape(source['role'])} · {_escape(source['url'])}",
            styles["small"]))
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        "Metodología: EBITDA = EBIT + D&A; DCF de FCFF con valor terminal Gordon; "
        "porcentajes en puntos porcentuales; datos ausentes marcados como no disponibles. "
        "Este documento no es una recomendación de inversión.",
        styles["small"]))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()


def _escape(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))

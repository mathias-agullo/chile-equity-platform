"""Generador de informes determinístico.

El informe se construye con reglas y datos de la plataforma. No usa IA. Cada
bloque declara su naturaleza:

* ``fact``        → dato observado, con fuente.
* ``calculation`` → resultado de una fórmula reproducible.
* ``assumption``  → supuesto (por defecto o del usuario).
* ``analysis``    → interpretación textual generada por reglas; nunca se
  presenta como hecho ni como recomendación de inversión.
"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.analytics import growth as growth_engine
from app.analytics import market as market_analytics
from app.analytics.comparables import build_comparison
from app.analytics.panel import load_panel
from app.analytics.quality import quality_report
from app.analytics.ratios import compute_ratio_series
from app.domain.catalog import BY_TICKER
from app.domain.models import Assumption
from app.ingest.pipeline import data_freshness
from app.providers.base import utc_now
from app.storage import repository as repo
from app.valuation.bank import value_bank
from app.valuation import service as valuation_service
from app.valuation.dcf import DCFResult
from app.valuation.sensitivity import ScenarioSet


class ReportBlock(BaseModel):
    kind: Literal["fact", "calculation", "assumption", "analysis", "table", "list", "warning"]
    text: str | None = None
    items: list[str] = Field(default_factory=list)
    table: dict | None = None
    evidence: list[str] = Field(default_factory=list)


class ReportSection(BaseModel):
    id: str
    title: str
    blocks: list[ReportBlock] = Field(default_factory=list)


class Report(BaseModel):
    ticker: str
    company_name: str
    generated_at: str
    currency: str | None = None
    disclaimer: str = (
        "Documento generado automáticamente con datos públicos. No constituye asesoría "
        "financiera ni recomendación de inversión. Los supuestos son editables y deben "
        "ser validados por un analista."
    )
    sections: list[ReportSection] = Field(default_factory=list)
    sources: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Formato
# ---------------------------------------------------------------------------
def fmt_num(value: float | None, decimals: int = 0) -> str:
    if value is None:
        return "n/d"
    text = f"{value:,.{decimals}f}"
    return text.replace(",", "X").replace(".", ",").replace("X", ".")


def _price(value: float | None) -> str:
    # Precios en USD son centavos: un decimal los dejaría en cero.
    return fmt_num(value, 4 if (value or 0) < 1 else 1)


def _range(result: DCFResult, currency: str | None) -> str:
    # Precios en USD son centavos: un decimal los dejaría en cero.
    decimals = 4 if (result.high or 0) < 1 else 1
    low = "sin valor" if result.low is None else fmt_num(result.low, decimals)
    return f"{low} a {fmt_num(result.high, decimals)} {currency}"


def fmt_money(value: float | None, currency: str | None) -> str:
    if value is None:
        return "no disponible"
    sign = "-" if value < 0 else ""
    v = abs(value)
    if v >= 1e12:
        text = f"{v / 1e12:,.2f} billones"
    elif v >= 1e9:
        text = f"{v / 1e9:,.1f} miles de millones"
    elif v >= 1e6:
        text = f"{v / 1e6:,.1f} millones"
    else:
        text = f"{v:,.0f}"
    text = text.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sign}{currency or ''} {text}".strip()


def fmt_pct(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return "no disponible"
    return f"{fmt_num(value, decimals)}%"


def _metric_last(series: list, key: str) -> float | None:
    for node in reversed(series):
        if node.key == key:
            return node.value
    return None


def _ratio_map(panel) -> dict[str, list]:
    return {s.key: s.values for s in compute_ratio_series(panel)}


# ---------------------------------------------------------------------------
# Construcción
# ---------------------------------------------------------------------------
def build_report(
    conn: sqlite3.Connection,
    ticker: str,
    overrides: dict | None = None,
    wacc_overrides: dict | None = None,
) -> Report:
    row = repo.get_company_row(conn, ticker)
    seed = BY_TICKER.get(ticker)
    panel = load_panel(conn, ticker, "annual")
    quality = quality_report(conn, ticker)
    freshness = data_freshness(conn, ticker)
    currency = panel.currency
    sections: list[ReportSection] = []
    sources: list[dict] = [
        {"name": "Yahoo Finance", "role": "Precios y estados financieros complementarios",
         "url": f"https://finance.yahoo.com/quote/{ticker}"},
        {"name": "mindicador.cl", "role": "Indicadores macro (fuente secundaria)",
         "url": "https://mindicador.cl"},
    ]

    if panel.is_empty():
        return Report(
            ticker=ticker, company_name=seed.name if seed else ticker,
            generated_at=utc_now(), currency=None,
            sections=[ReportSection(id="sin_datos", title="Sin datos",
                                    blocks=[ReportBlock(kind="warning", text="No hay estados financieros cargados.")])],
            sources=sources,
        )

    idx = len(panel.periods) - 1
    latest = panel.periods[idx]
    revenue = panel.get("revenue", idx)
    ebitda = panel.ebitda(idx)[0]
    net_income = panel.get("net_income_parent", idx) or panel.get("net_income", idx)
    ratios = _ratio_map(panel)
    growth_blocks = growth_engine.growth_blocks(panel)
    cagrs = growth_engine.cagr_set(panel)
    price = valuation_service._last_close(conn, ticker)
    snapshot = None
    try:
        snapshot = valuation_service.market_snapshot_for(conn, ticker)
    except Exception:  # noqa: BLE001
        snapshot = None

    # 1. Resumen ejecutivo -------------------------------------------------
    roe = _metric_last(ratios.get("roe", []), "roe") if "roe" in ratios else None
    margin = _metric_last(ratios.get("ebitda_margin", []), "ebitda_margin") if "ebitda_margin" in ratios else None
    lev = _metric_last(ratios.get("net_debt_ebitda", []), "net_debt_ebitda") if "net_debt_ebitda" in ratios else None
    exec_blocks = [
        ReportBlock(
            kind="fact",
            text=(
                f"{seed.legal_name if seed else ticker} ({ticker}) pertenece al sector "
                f"{seed.sector if seed else 'no clasificado'} y a la industria "
                f"{seed.industry if seed else 'no clasificada'}."
            ),
            evidence=[f"Catálogo de empresas — {seed.exchange if seed else 'Bolsa de Santiago'}"],
        ),
        ReportBlock(
            kind="calculation",
            text=(
                f"En el ejercicio {latest.fiscal_year}, los ingresos alcanzaron "
                f"{fmt_money(revenue, currency)}; el EBITDA {fmt_money(ebitda, currency)} y "
                f"la utilidad atribuible {fmt_money(net_income, currency)}. "
                f"ROE {fmt_pct(roe)}; margen EBITDA {fmt_pct(margin)}; "
                f"deuda neta/EBITDA {fmt_num(lev, 2)}x."
            ),
            evidence=[
                "EBITDA = EBIT + D&A",
                f"Fuente de los estados: {latest.source}",
            ],
        ),
    ]
    if snapshot and snapshot.price:
        exec_blocks.append(ReportBlock(
            kind="fact",
            text=f"Último precio disponible: {fmt_num(snapshot.price, 2)} {snapshot.currency} "
                 f"al {snapshot.as_of.isoformat() if snapshot.as_of else 's/f'}.",
            evidence=[snapshot.source or "yahoo_finance"],
        ))
    sections.append(ReportSection(id="resumen", title="1. Resumen ejecutivo", blocks=exec_blocks))

    # 2. Descripción del negocio ------------------------------------------
    sections.append(ReportSection(id="negocio", title="2. Descripción del negocio", blocks=[
        ReportBlock(kind="fact", text=seed.description if seed else "Sin descripción.",
                    evidence=["Ficha de la empresa (catálogo)"]),
        ReportBlock(kind="fact", items=list(seed.notes) if seed else [],
                    text="Factores estructurales a considerar:"),
        ReportBlock(kind="fact", text=(
            f"Moneda de reporte: {currency or 'no informada'}. "
            f"Bolsa: {seed.exchange if seed else 'Bolsa de Santiago'}. "
            f"RUT: {seed.rut if seed and seed.rut_verified else 'no verificado'}."
        )),
    ]))

    # 3. Industria ---------------------------------------------------------
    peers = build_comparison(conn, ticker)
    peer_rows = [r for r in peers.rows if r.ticker != ticker]
    industry_blocks = [
        ReportBlock(kind="fact", text=(
            f"Grupo industrial: {seed.industry_group if seed else 'n/d'}. "
            f"Comparables del catálogo: {', '.join(r.name for r in peer_rows) or 'ninguno'}."
        )),
    ]
    if peer_rows:
        industry_blocks.append(ReportBlock(
            kind="table",
            table={
                "columns": ["Empresa", "Margen EBITDA", "ROE", "Deuda neta/EBITDA", "EV/EBITDA"],
                "rows": [
                    [r.name, fmt_pct(r.ebitda_margin), fmt_pct(r.roe),
                     fmt_num(r.net_debt_ebitda, 2) + "x" if r.net_debt_ebitda is not None else "n/d",
                     fmt_num(r.ev_ebitda, 1) + "x" if r.ev_ebitda is not None else "n/d"]
                    for r in peer_rows
                ],
            },
        ))
    industry_blocks.append(ReportBlock(
        kind="analysis",
        text=("La comparación usa indicadores adimensionales. Las diferencias de tamaño, "
              "moneda y estructura societaria limitan la comparabilidad directa."),
    ))
    sections.append(ReportSection(id="industria", title="3. Análisis de industria", blocks=industry_blocks))

    # 4. Evolución financiera ---------------------------------------------
    evolution_rows = []
    for i, period in enumerate(panel.periods):
        evolution_rows.append([
            str(period.fiscal_year),
            fmt_money(panel.get("revenue", i), currency),
            fmt_money(panel.ebitda(i)[0], currency),
            fmt_money(panel.get("ebit", i), currency),
            fmt_money(panel.get("net_income_parent", i) or panel.get("net_income", i), currency),
            fmt_money(panel.get("operating_cash_flow", i), currency),
            fmt_money(panel.get("capex", i), currency),
        ])
    sections.append(ReportSection(id="evolucion", title="4. Evolución financiera", blocks=[
        ReportBlock(kind="table", table={
            "columns": ["Período", "Ingresos", "EBITDA", "EBIT", "Utilidad neta",
                        "Flujo operacional", "CAPEX"],
            "rows": evolution_rows,
        }),
        ReportBlock(kind="calculation", items=[
            f"CAGR {c.years} años de {c.metric}: {fmt_pct(c.cagr)}"
            + (f" ({c.reason})" if c.cagr is None and c.reason else "")
            for c in cagrs
        ]),
        ReportBlock(kind="warning", text=(
            f"Cobertura: {len(panel.periods)} períodos anuales. "
            + ("El análisis de tendencias largas es limitado."
               if len(panel.periods) < 5 else "Cobertura suficiente para tendencias de 5 años.")
        )),
    ]))

    # 5. Rentabilidad y eficiencia ----------------------------------------
    def series_table(keys: list[str]) -> dict:
        rows = []
        for key in keys:
            series = ratios.get(key, [])
            if not series:
                continue
            label = series[0].label
            unit = series[0].unit
            values = []
            for m in series:
                if m.value is None:
                    values.append("n/d")
                elif unit == "%":
                    values.append(fmt_num(m.value, 1))
                else:
                    values.append(fmt_num(m.value, 2))
            rows.append([label, *values])
        return {"columns": ["Indicador", *[f"{p.fiscal_year}" for p in panel.periods]],
                "rows": rows}

    sections.append(ReportSection(id="rentabilidad", title="5. Rentabilidad y eficiencia", blocks=[
        ReportBlock(kind="table", table=series_table(
            ["gross_margin", "ebitda_margin", "ebit_margin", "net_margin", "roe", "roa", "roic"])),
        ReportBlock(kind="table", table=series_table(
            ["asset_turnover", "inventory_turnover", "dso", "dpo"])),
        ReportBlock(kind="analysis", text=(
            "Los márgenes se leen mejor contra la propia historia y contra comparables del "
            "mismo grupo industrial. El ROIC usa NOPAT y capital invertido promedio.")),
    ]))

    # 6. Endeudamiento -----------------------------------------------------
    sections.append(ReportSection(id="endeudamiento", title="6. Endeudamiento y liquidez", blocks=[
        ReportBlock(kind="table", table=series_table(
            ["debt_ebitda", "net_debt_ebitda", "liabilities_assets", "debt_equity",
             "interest_coverage", "current_ratio", "quick_ratio"])),
        ReportBlock(kind="fact", text=(
            f"Deuda financiera de cierre: {fmt_money(panel.get('total_debt', idx), currency)}; "
            f"caja: {fmt_money(panel.get('cash_and_equivalents', idx), currency)}; "
            f"deuda neta: {fmt_money(panel.get('net_debt', idx), currency)}."
        )),
        ReportBlock(kind="warning", text=(
            "Los ratios de liquidez y deuda/EBITDA no son aplicables a bancos."
            if panel.is_financial else
            "La deuda consolidada puede incluir financiamiento de filiales no operativas; revisar notas del balance."
        )),
    ]))

    # 7. Mercado -----------------------------------------------------------
    market_blocks: list[ReportBlock] = []
    if snapshot and snapshot.price:
        rets = market_analytics.return_table(
            repo.load_prices(conn, ticker)["adj_close"].dropna())
        market_blocks.append(ReportBlock(kind="fact", text=(
            f"Precio {fmt_num(snapshot.price, 2)} {snapshot.currency}; capitalización "
            f"{fmt_money(snapshot.market_cap, snapshot.currency)}; "
            f"rango 52 semanas {fmt_num(snapshot.week52_low, 2)} – {fmt_num(snapshot.week52_high, 2)}; "
            f"beta {fmt_num(snapshot.beta, 2)}."
            + (f" {snapshot.market_cap_note}" if snapshot.market_cap_note else "")
        ), evidence=[snapshot.beta_note or "Beta no calculable"]))
        market_blocks.append(ReportBlock(kind="table", table={
            "columns": ["Ventana", "Retorno", "Volatilidad anual.", "Máx. caída", "Observaciones"],
            "rows": [[r.window, fmt_pct(r.total_return), fmt_pct(r.annualized_volatility),
                      fmt_pct(r.max_drawdown), str(r.observations)] for r in rets],
        }))
    else:
        market_blocks.append(ReportBlock(kind="warning", text="Sin datos de mercado disponibles."))
    market_blocks.append(ReportBlock(kind="warning", text=(
        "El benchmark es un índice propio equiponderado, no el IPSA oficial, porque Yahoo "
        "no publica la serie del IPSA." if not snapshot or not snapshot.beta else
        "Beta estimada contra un índice proxy propio (no es la beta oficial del IPSA).")))
    sections.append(ReportSection(id="mercado", title="7. Análisis de mercado", blocks=market_blocks))

    # 8. Valorización ------------------------------------------------------
    valuation_blocks: list[ReportBlock] = []
    dcf_result: DCFResult | None = None
    wacc_result = None
    bank_notes: list[str] = []
    if panel.is_financial:
        bank = value_bank(conn, ticker)
        if bank.supported:
            bank_notes = bank.notes
            valuation_blocks.append(ReportBlock(kind="calculation", text=(
                f"Modelo de retorno en exceso (banco): valor por acción {fmt_num(bank.value_per_share, 1)} "
                f"{currency}, rango {fmt_num(bank.low, 1)} – {fmt_num(bank.high, 1)}. "
                f"Precio actual {fmt_num(bank.current_price, 1)} {currency}; potencial "
                f"{fmt_pct(None if bank.upside is None else bank.upside * 100)}."
            ), evidence=[
                f"ROE promedio {fmt_pct(bank.roe * 100)}",
                f"Costo del patrimonio {fmt_pct(bank.cost_of_equity * 100)} (rango ±1 punto)",
                f"g {fmt_pct(bank.growth * 100)}",
                f"Valor libro por acción {fmt_num(bank.book_value_per_share, 1)} {currency}",
            ]))
            valuation_blocks.extend(ReportBlock(kind="warning", text=m) for m in bank.notes)
        else:
            valuation_blocks.append(ReportBlock(kind="warning",
                                                text=f"Valorización no disponible: {bank.reason}"))
    else:
        try:
            dcf_result, wacc_result, _warnings = valuation_service.value_ticker(
                conn, ticker, overrides, wacc_overrides)
        except Exception as exc:  # noqa: BLE001
            valuation_blocks.append(ReportBlock(kind="warning",
                                                text=f"Valorización no disponible: {exc}"))
    review = [c.message for c in dcf_result.checks if c.code == "review_note"] if dcf_result else bank_notes
    if dcf_result:
        valuation_blocks.append(ReportBlock(kind="calculation", text=(
            f"Enterprise value {fmt_money(dcf_result.enterprise_value, currency)}; "
            f"equity value {fmt_money(dcf_result.equity_value, currency)}; "
            + (f"valor por acción NO CONCLUYENTE, rango {_range(dcf_result, currency)}. "
               f"Precio actual {_price(dcf_result.current_price)} {currency}."
               if dcf_result.level == "no_concluyente" else
               f"valor por acción {fmt_num(dcf_result.value_per_share, 1)} {currency} "
               f"(orientativo, rango {_range(dcf_result, currency)}). "
               f"Precio actual {_price(dcf_result.current_price)} {currency}; "
               f"potencial {fmt_pct(None if dcf_result.upside is None else dcf_result.upside * 100)}.")
        ), evidence=[
            f"WACC {fmt_pct((dcf_result.terminal.wacc or 0) * 100, 2)}",
            f"g {fmt_pct((dcf_result.terminal.growth or 0) * 100, 2)}",
            f"Valor terminal = {fmt_pct((dcf_result.terminal_value_share_of_ev or 0) * 100)} del EV",
        ]))
        valuation_blocks.extend(ReportBlock(kind="warning", text=m) for m in review)
        valuation_blocks.append(ReportBlock(kind="table", table={
            "columns": ["Año", "Ingresos", "EBITDA", "EBIT", "NOPAT", "CAPEX", "ΔCT", "FCFF", "VP"],
            "rows": [[
                str(r.year), fmt_money(r.revenue, currency), fmt_money(r.ebitda, currency),
                fmt_money(r.ebit, currency), fmt_money(r.nopat, currency),
                fmt_money(r.capex, currency), fmt_money(r.delta_nwc, currency),
                fmt_money(r.fcff, currency), fmt_money(r.pv_fcff, currency),
            ] for r in dcf_result.projections],
        }))
        assumptions = list(dcf_result.assumptions.values())
        valuation_blocks.append(ReportBlock(kind="assumption", items=[
            f"{k}: {fmt_pct(a.value * 100, 2) if a.unit == '%' and a.value is not None else fmt_num(a.value, 2)} "
            f"— {a.kind}" + (f" ({a.source})" if a.source else "")
            for k, a in dcf_result.assumptions.items()
        ]))
        if dcf_result.checks:
            valuation_blocks.append(ReportBlock(kind="list", items=[
                f"[{c.level}] {c.message}" for c in dcf_result.checks if c.code != "review_note"]))
    sections.append(ReportSection(id="valorizacion", title="8. Valorización", blocks=valuation_blocks))

    # 9. Comparación sectorial --------------------------------------------
    sections.append(ReportSection(id="comparables", title="9. Comparación sectorial", blocks=[
        ReportBlock(kind="table", table={
            "columns": ["Empresa", "Crec. ingresos", "Margen EBITDA", "ROE", "Deuda neta/EBITDA", "P/E", "EV/EBITDA"],
            "rows": [[
                r.name, fmt_pct(r.revenue_growth), fmt_pct(r.ebitda_margin), fmt_pct(r.roe),
                fmt_num(r.net_debt_ebitda, 2) if r.net_debt_ebitda is not None else "n/d",
                fmt_num(r.pe, 1) if r.pe is not None else "n/d",
                fmt_num(r.ev_ebitda, 1) if r.ev_ebitda is not None else "n/d",
            ] for r in peers.rows],
        }),
        ReportBlock(kind="list", items=peers.notes),
    ]))

    # 10. Riesgos y oportunidades -----------------------------------------
    risks = [
        f"[{i.level.value}] {i.message}"
        for i in quality.issues if i.level.value in ("error", "warning")
    ][:12]
    if dcf_result and dcf_result.terminal_value_share_of_ev and dcf_result.terminal_value_share_of_ev > 0.8:
        risks.append("La valorización depende mayoritariamente del valor terminal.")
    if snapshot and snapshot.stale_days and snapshot.stale_days > 3:
        risks.append(f"Los precios tienen {snapshot.stale_days} días de antigüedad.")
    if seed and seed.notes:
        risks.extend(f"Factor estructural: {n}" for n in seed.notes)
    sections.append(ReportSection(id="riesgos", title="10. Riesgos y oportunidades", blocks=[
        ReportBlock(kind="list", items=risks or ["Sin alertas automáticas registradas."]),
        ReportBlock(kind="analysis", text=(
            "Se listan señales objetivas (calidad de datos, concentración del valor terminal, "
            "exposición sectorial declarada). No constituyen una evaluación de riesgo "
            "crediticio ni una opinión de inversión.")),
    ]))

    # 11. Conclusión -------------------------------------------------------
    conclusion = "No hay una valorización calculada; la conclusión se limita a la situación financiera observada."
    if dcf_result and dcf_result.level == "no_concluyente":
        conclusion = (
            f"La valorización no es concluyente: según los supuestos, el valor por acción va de "
            f"{_range(dcf_result, currency)}, contra un precio de "
            f"{_price(dcf_result.current_price)} {currency}."
        )
    elif dcf_result and dcf_result.upside is not None:
        direction = "por encima" if dcf_result.upside > 0 else "por debajo"
        conclusion = (
            f"El valor por acción del DCF ({fmt_num(dcf_result.value_per_share, 1)} {currency}) "
            f"se sitúa {fmt_pct(abs(dcf_result.upside) * 100)} {direction} del precio de mercado. "
            "El resultado es sensible a WACC y g; revisar las matrices de sensibilidad antes de "
            "usar la cifra."
        )
    sections.append(ReportSection(id="conclusion", title="11. Conclusión analítica", blocks=[
        *[ReportBlock(kind="warning", text=m) for m in review],
        ReportBlock(kind="analysis", text=conclusion),
        ReportBlock(kind="assumption", text=(
            "Las conclusiones dependen de supuestos editables y de la calidad de los datos "
            f"(score {fmt_num(quality.score, 1)}/100, {len(panel.periods)} períodos)."
        )),
        ReportBlock(kind="warning", text=(
            f"Antigüedad de datos: estados financieros {freshness.get('statements_age_days')} días; "
            f"precios {freshness.get('prices_age_days')} días."
        )),
    ]))

    return Report(
        ticker=ticker, company_name=seed.name if seed else ticker,
        generated_at=utc_now(), currency=currency, sections=sections, sources=sources,
    )


def report_to_markdown(report: Report) -> str:
    lines = [f"# {report.company_name} ({report.ticker})", "",
             f"Generado: {report.generated_at}", "", f"> {report.disclaimer}", ""]
    for section in report.sections:
        lines.append(f"## {section.title}")
        lines.append("")
        for block in section.blocks:
            if block.text:
                prefix = {"fact": "**Dato.** ", "calculation": "**Cálculo.** ",
                          "assumption": "**Supuesto.** ", "analysis": "**Análisis.** ",
                          "warning": "**Advertencia.** "}.get(block.kind, "")
                lines.append(prefix + block.text)
            if block.items:
                for item in block.items:
                    lines.append(f"- {item}")
            if block.table:
                columns = block.table.get("columns", [])
                lines.append("| " + " | ".join(map(str, columns)) + " |")
                lines.append("|" + "|".join(["---"] * len(columns)) + "|")
                for row in block.table.get("rows", []):
                    lines.append("| " + " | ".join(map(str, row)) + " |")
            lines.append("")
    return "\n".join(lines)

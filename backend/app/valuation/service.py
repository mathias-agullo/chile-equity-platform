"""Capa de servicio de valorización.

Une datos observados, cálculos y supuestos del usuario en un objeto
``DCFInputs`` trazable. Regla central: un supuesto **nunca** se presenta como
dato. Cada valor lleva ``kind`` (observed/computed/assumption_default/
user_input), su fuente y una justificación.

Si falta un insumo crítico (acciones, deuda, ingresos), el modelo no se ejecuta
y se devuelve el motivo, en lugar de completar con ceros.
"""

from __future__ import annotations

import sqlite3
from datetime import date

import pandas as pd

from app.analytics import market as market_analytics
from app.analytics.panel import FinancialPanel, load_panel
from app.core import cache
from app.core.config import DATA_DIR, DEFAULT_DCF_HORIZON
from app.domain import supuestos
from app.domain.catalog import COMPANIES, SHARE_STRUCTURES
from app.domain.models import Assumption, MarketSnapshot, MultipleOut
from app.storage import repository as repo
from app.valuation.dcf import DCFCheck, DCFInputs, DCFResult, run_dcf
from app.valuation.notes import GENERAL, confidence, review_notes
from app.valuation.sensitivity import SensitivityMatrix, ScenarioSet, two_way
from app.valuation.sensitivity import scenarios as build_scenarios
from app.valuation.checks import InputError, check_rate, date_gap_note
from app.valuation.wacc import WACCInputs, WACCResult, compute_wacc, default_wacc_inputs

DEFAULT_ERP = supuestos.EQUITY_RISK_PREMIUM.value  # supuesto explícito, no constante universal
DEFAULT_TAX = 0.27
# Umbral de credibilidad de la D&A informada (0,3% de los ingresos). Por debajo
# de este nivel se considera que la fuente no capturó la partida.
MIN_DA_PCT_REVENUE = 0.003
# Umbral de atención sobre la conversión de EBITDA a caja.
LOW_DA_ALERT = 0.010
HIGH_NWC_ALERT = 0.40
DEFAULT_EXIT_EV_EBITDA = 6.5
# Requisitos para usar el modelo por drivers en lugar del FCFF observado.
MIN_DRIVER_DA_PCT = 0.015
MIN_DA_TO_CAPEX = 0.40


class ValuationUnsupported(Exception):
    def __init__(self, reason: str, method: str = "dcf_fcff"):
        super().__init__(reason)
        self.reason = reason
        self.short = reason
        self.method = method


# ---------------------------------------------------------------------------
# Datos base
# ---------------------------------------------------------------------------
IPSA_FILE = DATA_DIR / "ipsa.csv"  # opcional: columnas date,close,source


def _ipsa_series() -> pd.Series | None:
    """IPSA cargado a mano. Un archivo mal formado falla a la vista; no se ignora."""
    if not IPSA_FILE.exists():
        return None
    frame = pd.read_csv(IPSA_FILE, parse_dates=["date"])
    series = frame.set_index("date")["close"].astype(float).sort_index()
    gaps = series.index.to_series().diff().dt.days
    if series.index.has_duplicates or (series <= 0).any() or series.isna().any() or gaps.median() > 4:
        raise ValueError(f"{IPSA_FILE.name}: se esperan cierres diarios positivos y sin fechas repetidas.")
    series.name = f"IPSA ({frame['source'].iloc[0]})"
    return series


def benchmark_series(conn: sqlite3.Connection, exclude: str | None = None) -> pd.Series:
    """IPSA si está cargado; si no, índice equiponderado sin la empresa analizada."""
    ipsa = _ipsa_series()
    if ipsa is not None:
        return ipsa
    prices: dict[str, pd.DataFrame] = {}
    for company in COMPANIES:
        if company.ticker == exclude:
            continue
        frame = repo.load_prices(conn, company.ticker)
        if not frame.empty:
            prices[company.ticker] = frame
    index = market_analytics.build_equal_weight_index(prices)
    if index.empty:
        return pd.Series(dtype=float)
    name = market_analytics.BENCHMARK_NAME
    return index["level"].rename(f"{name}, sin {exclude}" if exclude else name)


def _quote(conn: sqlite3.Connection, symbol: str) -> tuple[dict, str | None]:
    """Cotización guardada. Yahoo solo se consulta si no hay ninguna: dos ejecuciones dan lo mismo."""
    from app.providers.base import utc_now
    from app.providers.yahoo import YahooFinanceProvider

    stored = repo.load_quote(conn, symbol)
    if stored[0]:
        return stored

    def fetch_and_save() -> dict:
        fresh = YahooFinanceProvider().fetch_quote(symbol)
        if not (fresh.get("shares_outstanding") or fresh.get("market_cap")):
            raise ValueError("cotización vacía")  # no pisar la guardada
        repo.save_quote(conn, symbol, fresh, utc_now())
        return fresh

    if cache.get(f"quote_network_disabled:{symbol}") is None:
        try:
            cache.get_or_set(f"quote:{symbol}", fetch_and_save, ttl_seconds=900)
        except Exception:  # noqa: BLE001 - el mercado es complementario
            pass
    return repo.load_quote(conn, symbol)


def _price_date(conn: sqlite3.Connection, ticker: str) -> date | None:
    """Fecha de la cotización guardada (consulta a Yahoo; Yahoo no informa la hora del precio)."""
    _, retrieved = repo.load_quote(conn, ticker)
    return date.fromisoformat(retrieved[:10]) if retrieved else None


def _fx_note(conn: sqlite3.Connection, currency: str | None) -> str | None:
    """Identifica el tipo de cambio usado para convertir el precio CLP."""
    if not currency or currency.upper() == "CLP":
        return None
    dolar = repo.macro_latest(conn).get("dolar")
    if not dolar:
        return "Sin tipo de cambio: el precio en USD no se pudo convertir."
    return (f"Precio convertido a {currency.upper()} con el dólar observado más reciente "
            f"({float(dolar['value']):,.2f} CLP por USD, dato del {str(dolar['date'])[:10]}, "
            f"fuente: {dolar['source']}). No es el tipo de la fecha de valorización.")


def _series_market_cap(conn: sqlite3.Connection, ticker: str, quote: dict,
                       last_close: float) -> tuple[float | None, str]:
    structure = SHARE_STRUCTURES[ticker]
    prices: dict[str, float | None] = {}
    for series, symbol in structure.symbols.items():
        other = quote if symbol == ticker else _quote(conn, symbol)[0]
        prices[series] = other.get("price")
    traded = quote.get("price") or last_close
    prices[structure.traded] = traded
    return structure.market_cap(prices, traded)


def market_snapshot_for(conn: sqlite3.Connection, ticker: str) -> MarketSnapshot:
    from app.providers.base import utc_now

    quote, quoted_at = _quote(conn, ticker)

    prices = repo.load_prices(conn, ticker)
    if prices.empty:
        return MarketSnapshot(ticker=ticker, currency=quote.get("currency"))

    company = repo.get_company_row(conn, ticker)
    panel = load_panel(conn, ticker, "annual")
    dividends = panel.latest("dividends_paid") if not panel.is_empty() else None
    dolar = repo.macro_latest(conn).get("dolar")
    fx = float(dolar["value"]) if dolar and dolar.get("value") else None

    structure = SHARE_STRUCTURES.get(ticker)
    cap_note = None
    if structure:  # Yahoo informa solo la serie transada
        cap, cap_note = _series_market_cap(
            conn, ticker, quote, float(prices["close"].dropna().iloc[-1]))
        quote = {**quote, "shares_outstanding": structure.total, "market_cap": cap}

    result = market_analytics.snapshot(
        ticker,
        prices,
        quote=quote,
        fx_cpl_usd=fx,
        source="yahoo_finance",
        retrieved_at=quoted_at or utc_now(),
        bench_series=benchmark_series(conn, exclude=ticker),
        dividends_paid=dividends,
        reporting_currency=company["reporting_currency"] if company else None,
    )
    result.market_cap_note = cap_note
    return result


def _last_close(conn: sqlite3.Connection, ticker: str) -> float | None:
    prices = repo.load_prices(conn, ticker)
    if prices.empty:
        return None
    series = prices["close"].dropna()
    return float(series.iloc[-1]) if not series.empty else None


def _fx_to_currency(conn: sqlite3.Connection, reporting_currency: str | None) -> float | None:
    """Factor para pasar de CLP (moneda de cotización) a moneda de reporte."""
    if reporting_currency and reporting_currency.upper() == "CLP":
        return 1.0
    dolar = repo.macro_latest(conn).get("dolar")
    return float(dolar["value"]) if dolar and dolar.get("value") else None


def _price_in_currency(
    conn: sqlite3.Connection, ticker: str, currency: str | None
) -> float | None:
    """Precio de cierre convertido a la moneda de reporte del modelo.

    Las acciones chilenas cotizan en CLP, mientras varias empresas reportan en
    USD. Comparar un valor por acción en USD con un precio en CLP produciría un
    ``upside`` falso.
    """
    price = _last_close(conn, ticker)
    if price is None:
        return None
    if currency and currency.upper() != "CLP":
        fx = _fx_to_currency(conn, currency)
        return price / fx if fx else None
    return price


# ---------------------------------------------------------------------------
# Defaults desde datos
# ---------------------------------------------------------------------------
def _mean(values: list[float | None]) -> float | None:
    present = [v for v in values if v is not None]
    return sum(present) / len(present) if present else None


def _clip(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _recent(panel: FinancialPanel, item: str, n: int = 3) -> list[float | None]:
    total = len(panel.periods)
    return [panel.get(item, total - 1 - k) for k in range(n) if total - 1 - k >= 0]


def _historical_growth(panel: FinancialPanel, n: int = 3) -> tuple[float | None, list[float]]:
    total = len(panel.periods)
    growth: list[float] = []
    for k in range(n):
        idx = total - 1 - k
        if idx <= 0:
            break
        current = panel.get("revenue", idx)
        previous = panel.get("revenue", idx - 1)
        if current is not None and previous and previous > 0:
            growth.append(current / previous - 1.0)
    if not growth:
        return None, []
    ordered = sorted(growth)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
    return median, ordered


def _da_value(panel: FinancialPanel, idx: int) -> tuple[float | None, str | None]:
    """D&A observada, en orden explícito de procedencia.

    1. D&A del estado de resultados;
    2. D&A del estado de flujo;
    3. implícita en el EBITDA reportado (EBITDA − EBIT), solo si es positiva
       y no supera el 30% de los ingresos.

    El tercer paso existe porque algunos proveedores no publican la línea de
    depreciación pero sí un EBITDA que la incluye. Nunca se asume cero.
    """
    revenue = panel.get("revenue", idx)
    limit = revenue * 0.30 if revenue and revenue > 0 else None

    def plausible(value: float | None) -> bool:
        return value is not None and value > 0 and (limit is None or value <= limit)

    da = panel.get("depreciation_amortization", idx)
    if plausible(da):
        return da, "estado de resultados"
    cf = panel.get("depreciation_cf", idx)
    if plausible(cf):
        return cf, "estado de flujo"
    reported_ebitda = panel.get("ebitda_reported", idx)
    ebit = panel.get("ebit", idx)
    if reported_ebitda is not None and ebit is not None:
        implied = reported_ebitda - ebit
        if plausible(implied):
            return implied, "implícita en EBITDA reportado − EBIT"
    return None, None


def _da_ratio(panel: FinancialPanel, idx: int) -> tuple[float, str]:
    """D&A sobre ingresos. Nunca se reemplaza por cero.

    Si el último período no informa D&A, se usa el promedio de hasta cuatro
    períodos con dato disponible, lo que se informa como cálculo histórico.
    Un ratio ínfimo delata una fuente incompleta: se rechaza antes que producir
    un flujo de caja libre distorsionado.
    """
    ratios: list[float] = []
    detail: list[str] = []
    for k in range(4):
        i = idx - k
        if i < 0:
            break
        da, source = _da_value(panel, i)
        revenue = panel.get("revenue", i)
        if da is not None and revenue and revenue > 0:
            ratios.append(da / revenue)
            detail.append(f"{panel.periods[i].fiscal_year} ({source})")
    if not ratios:
        raise ValuationUnsupported(
            "No se dispone de depreciación y amortización en los estados financieros "
            "cargados. El DCF la requiere para convertir EBITDA en EBIT y para calcular "
            "el flujo de caja libre; no se asume cero. Cargue la D&A desde el estado de "
            "flujo o el informe oficial (CMF) para habilitar la valorización."
        )
    value = _clip(sum(ratios) / len(ratios), 0.0, 0.30)
    if value < MIN_DA_PCT_REVENUE:
        raise ValuationUnsupported(
            "La depreciación y amortización informada por la fuente es prácticamente nula "
            f"({value:.2%} de los ingresos) pese a que la empresa invierte en activos fijos. "
            "Esto indica que el proveedor no publica la línea de D&A y no que la empresa no "
            "deprecie; usarla distorsionaría el margen EBITDA y el flujo de caja libre. "
            "Cargue la D&A oficial (CMF / memoria anual) mediante el importador manual."
        )
    scope = "último período" if len(ratios) == 1 else f"promedio de {len(ratios)} períodos"
    return value, f"D&A / ingresos: {scope} — " + ", ".join(detail) + "."


def _ebitda_and_source(panel: FinancialPanel, idx: int) -> tuple[float | None, str]:
    value, source = panel.ebitda(idx)
    labels = {"derived": "calculado (EBIT + D&A)", "reported": "reportado"}
    return value, labels.get(source, "no disponible")


def _tax_rate(panel: FinancialPanel) -> tuple[float | None, str]:
    idx = len(panel.periods) - 1
    pretax = panel.get("pretax_income", idx)
    tax = panel.get("income_tax", idx)
    if pretax and tax is not None and pretax > 0:
        rate = tax / pretax
        if 0 <= rate <= 1:
            return rate, "Tasa efectiva: impuesto / utilidad antes de impuestos."
    return None, "No calculable con los datos del período."


def _leases(panel: FinancialPanel, idx: int) -> tuple[float, float] | None:
    """(pago anual, deuda) por arriendos. Solo se ajusta si están ambos: uno solo duplicaría."""
    paid = panel.get("lease_payments", idx)
    debt = panel.get("lease_liabilities", idx)
    return None if paid is None or not debt else (paid, debt)


def _bridge(panel: FinancialPanel, idx: int, warnings: list[str]) -> tuple[float, float]:
    """Deuda neta y minoritarios. Lo que falte se informa; sin caja no hay puente."""
    net_debt = panel.get("net_debt", idx)
    if net_debt is None or panel.get("cash_and_equivalents", idx) is None:
        raise ValuationUnsupported(
            "No se pudo determinar la deuda neta del último período (falta la deuda o la "
            "caja); el puente EV → Equity no es calculable."
        )
    missing = [label for item, label in (
        ("short_term_debt", "deuda corriente"),
        ("long_term_debt", "deuda no corriente"),
        ("minority_interest_bs", "participación no controladora"),
    ) if panel.get(item, idx) is None]
    if missing:
        warnings.append(
            "Sin dato de " + ", ".join(missing) + ": el puente EV → Equity la cuenta como cero. "
            "Verificar en el balance oficial."
        )
    leases = _leases(panel, idx)
    if leases:
        net_debt -= leases[1]
        if panel.get("lease_interest", idx) is None:
            warnings.append(
                "Sin el interés de arriendos: si el pago anual informado no lo incluye, "
                "el flujo está sobrestimado."
            )
    else:
        warnings.append(
            "Arriendos sin ajustar: falta el pago anual o la deuda por arriendos. Si la empresa "
            "arrienda activos, el flujo puede estar sobrestimado."
        )
    return net_debt, panel.get("minority_interest_bs", idx) or 0.0


def _final_year_fcff(inputs: DCFInputs) -> float | None:
    """Repite la aritmética del motor para conocer el FCFF del último año."""
    growth = inputs.padded(inputs.revenue_growth, "revenue_growth")
    margin = inputs.padded(inputs.ebitda_margin, "ebitda_margin")
    da_pct = inputs.padded(inputs.da_pct_revenue, "da_pct_revenue")
    capex_pct = inputs.padded(inputs.capex_pct_revenue, "capex_pct_revenue")
    nwc_pct = inputs.padded(inputs.nwc_pct_revenue, "nwc_pct_revenue")

    revenue = inputs.base_revenue
    nwc_prev = inputs.base_revenue * nwc_pct[0]
    fcff = None
    for t in range(inputs.projection_years):
        revenue = revenue * (1.0 + growth[t])
        ebitda = revenue * margin[t]
        ebit = ebitda - revenue * da_pct[t]
        nopat = ebit - max(ebit, 0.0) * inputs.tax_rate
        nwc = revenue * nwc_pct[t]
        fcff = nopat + revenue * da_pct[t] - revenue * capex_pct[t] - (nwc - nwc_prev)
        nwc_prev = nwc
    return fcff


def _guard_terminal_value(
    inputs: DCFInputs,
    panel: FinancialPanel,
    idx: int,
    market_cap: float | None,
    warnings: list[str],
) -> None:
    """Evita una perpetuidad de Gordon sobre un flujo terminal negativo.

    Si el FCFF del último año proyectado no es positivo, la fórmula de Gordon
    produce un valor terminal negativo sin sentido económico. En ese caso se
    usa un múltiplo de salida EV/EBITDA anclado al múltiplo de mercado actual
    (dato calculado); si no está disponible, un valor estándar editable.
    """
    if inputs.terminal_method != "gordon":
        return
    fcff = _final_year_fcff(inputs)
    if fcff is not None and fcff > 0:
        return

    ebitda, _ = _ebitda_and_source(panel, idx)
    multiple: float | None = None
    source = None
    kind = "assumption_default"
    if market_cap is not None and ebitda and ebitda > 0:
        ev_market = market_cap + inputs.net_debt + inputs.minority_interest - inputs.associates
        candidate = ev_market / ebitda
        if 2.0 <= candidate <= 20.0:
            multiple = round(candidate, 2)
            source = "EV/EBITDA de mercado al último cierre"
            kind = "computed"
    if multiple is None:
        multiple = DEFAULT_EXIT_EV_EBITDA

    inputs.terminal_method = "exit_multiple"
    inputs.exit_ev_ebitda = multiple
    rationale = (
        "El FCFF del último año proyectado es negativo: la perpetuidad de Gordon no es "
        "aplicable. Se usa un múltiplo de salida EV/EBITDA "
        + ("igual al múltiplo de mercado observado" if kind == "computed"
           else "estándar editable")
        + ". Es un supuesto de modelación, no un dato de la empresa."
    )
    inputs.assumptions["exit_ev_ebitda"] = Assumption(
        value=multiple, unit="x", kind=kind,  # type: ignore[arg-type]
        source=source, rationale=rationale,
    )
    warnings.append(
        "El flujo de caja libre proyectado es negativo en el último año; se reemplazó la "
        "perpetuidad de Gordon por un múltiplo de salida EV/EBITDA de "
        f"{multiple:.1f}x para evitar un valor terminal negativo."
    )


def _market_and_wacc(
    conn: sqlite3.Connection,
    ticker: str,
    panel: FinancialPanel,
    idx: int,
    period,
    tax_rate: float,
    tax_kind: str,
    warnings: list[str],
):
    """Bloque de mercado y costo de capital compartido por ambos modelos."""
    prices_exist = not repo.load_prices(conn, ticker).empty
    snapshot = market_snapshot_for(conn, ticker) if prices_exist else None
    shares_source = "Estados financieros"
    structure = SHARE_STRUCTURES.get(ticker)
    if structure:
        shares = structure.equivalent
        shares_note, shares_kind = structure.describe(), "computed"
        shares_source = structure.source
    elif snapshot and snapshot.shares_outstanding:
        shares_source = "Yahoo Finance"
        shares = float(snapshot.shares_outstanding)
        shares_note = ("Acciones en circulación informadas por Yahoo Finance "
                       f"(consulta del {(snapshot.retrieved_at or '')[:10]}).")
        shares_kind = "observed"
    else:
        shares = panel.get("shares_diluted", idx)
        shares_note = "Acciones diluidas promedio del estado de resultados."
        shares_kind = "computed" if shares else "assumption_default"

    beta_value = snapshot.beta if snapshot else None
    beta_obs = snapshot.beta_observations if snapshot else None
    beta_r2 = snapshot.beta_r_squared if snapshot else None
    if snapshot and snapshot.market_cap_note:
        warnings.append(snapshot.market_cap_note)
    if beta_value is None:
        warnings.append("No se pudo estimar beta; se usa 1,0 como supuesto neutral editable.")

    interest = panel.get("interest_expense", idx)
    total_debt = panel.get("total_debt", idx)
    leases = _leases(panel, idx)
    if leases and total_debt is not None:
        total_debt -= leases[1]  # los arriendos van como gasto en el flujo, no como deuda
        if interest is not None:
            interest -= panel.get("lease_interest", idx) or 0.0
    market_cap = None
    fx = _fx_to_currency(conn, panel.currency)
    if snapshot and snapshot.market_cap and fx:
        market_cap = snapshot.market_cap / fx

    wacc_inputs = default_wacc_inputs(
        beta_value=beta_value,
        beta_benchmark=snapshot.beta_benchmark if snapshot else None,
        beta_obs=beta_obs,
        beta_r2=beta_r2,
        interest_expense=interest,
        total_debt=total_debt,
        market_cap=market_cap,
        tax_rate_effective=tax_rate if tax_kind == "computed" else None,
        currency=(panel.currency or "CLP").upper(),
        as_of=period.end_date,
    )
    cur = (panel.currency or "CLP").upper()
    try:
        check_rate(f"la tasa libre de riesgo en {cur}", wacc_inputs.risk_free_rate)
        check_rate("la prima por riesgo de mercado", wacc_inputs.equity_risk_premium)
    except InputError as exc:
        raise ValuationUnsupported(
            f"{exc} Ingrésala en app/domain/supuestos.py (RISK_FREE[\"{cur}\"]); "
            "la plataforma no usa la TPM como respaldo."
        ) from exc

    wacc_result = compute_wacc(wacc_inputs)
    if wacc_result.wacc is None:
        raise ValuationUnsupported(
            "No se pudo construir el WACC con los datos disponibles. "
            + " ".join(wacc_result.warnings)
        )
    return (wacc_inputs, wacc_result, market_cap, snapshot, shares, shares_kind, shares_note,
            shares_source)


def _terminal_growth(wacc: float, warnings: list[str], currency: str = "CLP") -> float:
    rate = supuestos.terminal_growth(currency)
    if rate.value is None:
        raise ValuationUnsupported(f"Falta el crecimiento perpetuo en {currency}. {rate.justification}")
    terminal_growth = rate.value
    if wacc - terminal_growth < 0.02:
        terminal_growth = max(wacc - 0.03, 0.0)
        warnings.append(
            "Se redujo el crecimiento perpetuo para mantener un diferencial razonable "
            "respecto del WACC."
        )
    return terminal_growth


def _driver_diagnostics(panel: FinancialPanel, idx: int) -> tuple[bool, str]:
    """Decide si el modelo por drivers es defendible con las partidas cargadas."""
    revenue = panel.get("revenue", idx)
    if not revenue or revenue <= 0:
        return False, "no hay ingresos positivos en el último período."
    try:
        da_pct, _ = _da_ratio(panel, idx)
    except ValuationUnsupported as exc:
        return False, exc.reason
    capex = panel.get("capex", idx)
    if capex is None or capex <= 0:
        return False, "no hay CAPEX reportado en el último período."
    if da_pct < MIN_DRIVER_DA_PCT:
        return False, (
            f"la D&A informada equivale a {da_pct:.2%} de los ingresos, por debajo del "
            f"mínimo de credibilidad de {MIN_DRIVER_DA_PCT:.1%}."
        )
    if (revenue * da_pct) / capex < MIN_DA_TO_CAPEX:
        return False, (
            f"la D&A informada cubre solo {((revenue * da_pct) / capex):.0%} del CAPEX, "
            "lo que indica que la fuente no publica la partida completa."
        )
    return True, ""


def _review_notes(conn: sqlite3.Connection, ticker: str) -> list[str]:
    panel = load_panel(conn, ticker, "annual")
    if panel.is_empty():
        return []
    tax, _ = _tax_rate(panel)
    flows = [_observed_fcff(panel, i, DEFAULT_TAX if tax is None else tax)
             for i in range(len(panel.periods))]
    return review_notes(ticker, panel.periods[-1].fiscal_year, flows)


def build_default_inputs(
    conn: sqlite3.Connection, ticker: str
) -> tuple[DCFInputs, WACCInputs, WACCResult, list[str]]:
    try:
        return _default_inputs(conn, ticker)
    except ValuationUnsupported as exc:
        notes = _review_notes(conn, ticker)
        if notes:
            exc.short = notes[0].split(" (revisión")[0]
            exc.reason = f"{exc.reason} Nota: {' '.join(notes)}"
        raise


def _default_inputs(
    conn: sqlite3.Connection, ticker: str
) -> tuple[DCFInputs, WACCInputs, WACCResult, list[str]]:
    """Elige el modelo de FCFF defendible con los datos disponibles.

    * ``driver``: margen EBITDA, D&A, CAPEX y capital de trabajo observados.
    * ``fcff_direct``: FCFF tomado del estado de flujo (operacional − CAPEX +
      intereses después de impuestos), cuando la D&A del proveedor no es fiable.
    """
    panel = load_panel(conn, ticker, "annual")
    if panel.is_empty():
        raise ValuationUnsupported("No hay estados financieros anuales cargados.")
    if panel.is_financial:
        raise ValuationUnsupported(
            "El DCF de flujo libre no es aplicable a bancos e instituciones financieras. "
            "Se requiere un modelo específico (DDM o Excess Return Model), aún no implementado.",
            method="ddm",
        )
    idx = len(panel.periods) - 1
    revenue = panel.get("revenue", idx)
    if not revenue or revenue <= 0:
        raise ValuationUnsupported(
            "Los ingresos del último período no son positivos o no están disponibles."
        )

    ready, reason = _driver_diagnostics(panel, idx)
    if ready:
        return _build_driver_inputs(conn, ticker)

    ocf = panel.get("operating_cash_flow", idx)
    capex = panel.get("capex", idx)
    if ocf is None or capex is None:
        raise ValuationUnsupported(
            "No hay un modelo aplicable con las partidas cargadas. El modelo por drivers "
            f"no es defendible porque {reason} Además faltan flujo operacional o CAPEX "
            "para usar el modelo de FCFF observado."
        )
    return _build_direct_inputs(conn, ticker, reason)


def _build_driver_inputs(
    conn: sqlite3.Connection, ticker: str
) -> tuple[DCFInputs, WACCInputs, WACCResult, list[str]]:
    warnings: list[str] = []
    panel = load_panel(conn, ticker, "annual")
    idx = len(panel.periods) - 1
    period = panel.periods[idx]
    revenue = panel.get("revenue", idx)

    growth_median, growth_obs = _historical_growth(panel)
    if growth_median is None:
        growth_default = 0.0
        growth_note = "Sin historia suficiente: se asume crecimiento 0% (editable)."
        growth_kind = "assumption_default"
    else:
        growth_default = _clip(growth_median, -0.10, 0.25)
        clipped = " (acotado por prudencia)" if abs(growth_default - growth_median) > 1e-9 else ""
        growth_note = (
            "Mediana de las variaciones anuales observadas: "
            + ", ".join(f"{g:.1%}" for g in growth_obs) + clipped + "."
        )
        growth_kind = "computed"

    margins: list[float | None] = []
    for k in range(3):
        i = idx - k
        if i < 0:
            break
        ebitda_k, _ = _ebitda_and_source(panel, i)
        rev_k = panel.get("revenue", i)
        if ebitda_k is not None and rev_k and rev_k > 0:
            margins.append(ebitda_k / rev_k)
    margin_default = _clip(_mean(margins) or 0.0, 0.0, 0.65)
    margin_kind = "computed" if margins else "assumption_default"
    leases = _leases(panel, idx)
    if leases:
        lease_cost = leases[0] + (panel.get("lease_interest", idx) or 0.0)
        margin_default = max(margin_default - lease_cost / revenue, 0.0)

    da_pct, da_note = _da_ratio(panel, idx)
    if da_pct < LOW_DA_ALERT:
        warnings.append(
            f"La D&A informada equivale a {da_pct:.2%} de los ingresos, un nivel muy bajo "
            "para una empresa con inversión en activos fijos. Es probable que el proveedor "
            "no publique la partida completa: el margen EBITDA y el flujo de caja libre "
            "pueden quedar subestimados. Verifique con el estado de flujo oficial."
        )

    capex = panel.get("capex", idx)
    if capex is not None:
        capex += panel.get("other_lt_asset_purchases", idx) or 0.0
    capex_hist = [c for c in _recent(panel, "capex", 3) if c is not None]
    rev_hist = [r for r in _recent(panel, "revenue", 3) if r]
    if capex is not None and revenue:
        capex_ratio = _clip(capex / revenue, 0.0, 0.40)
        capex_kind = "computed"
        capex_note = "CAPEX y otros activos de largo plazo del último año sobre ingresos."
    elif capex_hist and rev_hist:
        capex_ratio = _clip(_mean([c / r for c, r in zip(capex_hist, rev_hist)]), 0.0, 0.40)
        capex_kind = "computed"
        capex_note = "Promedio de CAPEX/ingresos de los últimos períodos."
    else:
        capex_ratio = da_pct
        capex_kind = "assumption_default"
        capex_note = (
            "No hay CAPEX reportado: se asume igual a la depreciación (inversión de "
            "mantenimiento). Es un supuesto, no un dato."
        )

    ar = panel.get("accounts_receivable", idx)
    inv = panel.get("inventory", idx)
    ap = panel.get("accounts_payable", idx)
    if ar is not None and inv is not None and ap is not None and revenue:
        nwc_pct = _clip((ar + inv - ap) / revenue, -0.10, 0.50)
        nwc_kind = "computed"
        nwc_note = "Capital de trabajo operacional (CxC + Inventario − CxP) sobre ingresos."
        if nwc_pct >= HIGH_NWC_ALERT:
            warnings.append(
                f"El capital de trabajo implícito es {nwc_pct:.0%} de los ingresos, un nivel "
                "inusual. Puede incluir cuentas por cobrar de negocios financieros o partidas "
                "no operacionales; revise el supuesto antes de usar la valorización."
            )
    else:
        nwc_pct = 0.0
        nwc_kind = "assumption_default"
        nwc_note = (
            "Faltan componentes de capital de trabajo; se asume 0% de las ventas "
            "(sin inversión incremental). Supuesto editable."
        )

    tax_rate, tax_note = _tax_rate(panel)
    if tax_rate is None:
        tax_rate = DEFAULT_TAX
        tax_kind = "assumption_default"
        tax_note = "Se usa la tasa corporativa de referencia en Chile (27%). Confirmar."
    else:
        tax_kind = "computed"

    net_debt, minority = _bridge(panel, idx, warnings)
    associates = 0.0
    if panel.get("long_term_investments", idx):
        warnings.append(
            "Existen inversiones de largo plazo que no se suman automáticamente al valor "
            "del patrimonio para evitar doble conteo; revisar si corresponden a asociadas."
        )

    wacc_inputs, wacc_result, market_cap, snapshot, shares, shares_kind, shares_note, shares_source = (
        _market_and_wacc(conn, ticker, panel, idx, period, tax_rate, tax_kind, warnings)
    )
    if shares is None:
        raise ValuationUnsupported(
            "No se dispone de acciones en circulación verificables; el valor por acción "
            "no es calculable."
        )
    terminal_growth = _terminal_growth(wacc_result.wacc, warnings, panel.currency or "CLP")

    assumptions = {
        "base_revenue": Assumption(value=revenue, unit="currency", kind="observed",
                                   source=f"Estado de resultados {period.fiscal_year}",
                                   as_of=period.end_date,
                                   rationale="Ingresos operacionales del último período anual."),
        "revenue_growth": Assumption(value=growth_default, unit="%", kind=growth_kind,
                                     source="Estados financieros históricos" if growth_kind == "computed" else None,
                                     as_of=period.end_date, rationale=growth_note),
        "ebitda_margin": Assumption(value=margin_default, unit="%", kind=margin_kind,
                                    source="Estados financieros" if margin_kind == "computed" else None,
                                    as_of=period.end_date,
                                    rationale=("Promedio de márgenes EBITDA de hasta 3 períodos"
                                                   + (", menos pagos de arriendo." if leases else ".")
                                               if margins else "Sin margen observado; supuesto editable.")),
        "da_pct_revenue": Assumption(value=da_pct, unit="%",
                                     kind="computed",
                                     source="Estados financieros",
                                     as_of=period.end_date, rationale=da_note),
        "capex_pct_revenue": Assumption(value=capex_ratio, unit="%", kind=capex_kind,
                                         source="Estado de flujo de efectivo" if capex_kind == "computed" else None,
                                         as_of=period.end_date, rationale=capex_note),
        "nwc_pct_revenue": Assumption(value=nwc_pct, unit="%", kind=nwc_kind,
                                      source="Balance general" if nwc_kind == "computed" else None,
                                      as_of=period.end_date, rationale=nwc_note),
        "tax_rate": Assumption(value=tax_rate, unit="%", kind=tax_kind,
                               source="Estado de resultados" if tax_kind == "computed" else None,
                               as_of=period.end_date, rationale=tax_note),
        "wacc": Assumption(value=wacc_result.wacc, unit="%", kind="computed",
                           source="CAPM + estructura de capital", as_of=period.end_date,
                           rationale="Construido con los componentes del bloque WACC."),
        "terminal_growth": Assumption(value=terminal_growth, unit="%", kind="assumption_default",
                                      source=None, as_of=period.end_date,
                                      rationale="Crecimiento perpetuo nominal; no debe superar el "
                                                "crecimiento de largo plazo de la economía. Editable."),
        "net_debt": Assumption(value=net_debt, unit="currency", kind="computed",
                               source=f"Balance {period.fiscal_year}", as_of=period.end_date,
                               rationale="Deuda financiera total menos caja y equivalentes."),
        "minority_interest": Assumption(value=minority, unit="currency", kind="observed",
                                        source=f"Balance {period.fiscal_year}", as_of=period.end_date,
                                        rationale="Participación no controladora del balance."),
        "associates": Assumption(value=associates, unit="currency", kind="assumption_default",
                                 source=None, as_of=period.end_date,
                                 rationale="No se suman asociadas automáticamente (evita doble conteo)."),
        "shares_outstanding": Assumption(value=shares, unit="shares", kind=shares_kind,
                                         source=shares_source,
                                         as_of=period.end_date if shares_kind != "observed" else None,
                                         rationale=shares_note),
    }

    inputs = DCFInputs(
        model="driver",
        currency=panel.currency or "CLP",
        base_year=period.fiscal_year,
        base_revenue=revenue,
        projection_years=DEFAULT_DCF_HORIZON,
        revenue_growth=[growth_default],
        ebitda_margin=[margin_default],
        da_pct_revenue=[da_pct],
        capex_pct_revenue=[capex_ratio],
        nwc_pct_revenue=[nwc_pct],
        tax_rate=tax_rate,
        wacc=wacc_result.wacc,
        terminal_growth=terminal_growth,
        net_debt=net_debt,
        minority_interest=minority,
        associates=associates,
        shares_outstanding=shares,
        assumptions=assumptions,
    )
    _guard_terminal_value(inputs, panel, idx, market_cap, warnings)
    return inputs, wacc_inputs, wacc_result, warnings


def _observed_fcff(panel: FinancialPanel, i: int, tax_rate: float) -> float | None:
    """FCFF de un año: operacional − inversión + intereses que el operacional ya restó."""
    ocf = panel.get("operating_cash_flow", i)
    capex = panel.get("capex", i)
    if ocf is None or capex is None:
        return None
    paid = 0.0
    if _leases(panel, len(panel.periods) - 1):
        paid = panel.get("lease_payments", i)
        if paid is None:  # mezclar años con y sin arriendos distorsiona el promedio
            return None
    interest = panel.get("interest_paid_operating", i)
    if interest is None:  # sin la clasificación oficial: se usa el gasto financiero
        interest = panel.get("interest_expense", i) or 0.0
    other = panel.get("other_lt_asset_purchases", i) or 0.0
    lease_int = 0.0
    latest = len(panel.periods) - 1
    if _leases(panel, latest) and panel.get("lease_interest", latest) is not None:
        lease_int = panel.get("lease_interest", i)
        if lease_int is None:
            return None
    # el interés de arriendos es gasto operacional: no se suma de vuelta y, si el
    # operacional no lo restó (se paga en financiamiento), se resta aquí
    adjust = (interest - lease_int) * (1.0 - tax_rate) if interest else -lease_int
    return ocf - capex - other - paid + adjust


def _fcff_growth_history(panel: FinancialPanel) -> tuple[float | None, list[float]]:
    """Crecimiento histórico del FCFF observado (flujo operacional − CAPEX)."""
    series: list[float | None] = []
    for i in range(len(panel.periods)):
        ocf = panel.get("operating_cash_flow", i)
        capex = panel.get("capex", i)
        if ocf is not None and capex is not None:
            series.append(ocf - capex)
    growth: list[float] = []
    for prev, cur in zip(series, series[1:]):
        if prev and prev > 0 and cur is not None:
            growth.append(cur / prev - 1.0)
    if not growth:
        return None, []
    recent = growth[-3:]
    ordered = sorted(recent)
    mid = len(ordered) // 2
    median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
    return median, recent


def _build_direct_inputs(
    conn: sqlite3.Connection, ticker: str, driver_reason: str
) -> tuple[DCFInputs, WACCInputs, WACCResult, list[str]]:
    """DCF sobre el FCFF observado en el estado de flujo de efectivo.

    Se usa cuando la D&A del proveedor no permite reconstruir el margen EBITDA
    de forma fiable. El FCFF base sí está auditado en los estados cargados:
    FCFF = Flujo operacional − CAPEX − otros activos de largo plazo
    + intereses pagados en operación × (1 − t), promedio de hasta 3 años.
    """
    warnings: list[str] = [
        "El modelo por drivers no se usó porque " + driver_reason +
        " Se valoriza con el FCFF observado en el estado de flujo de efectivo, "
        "que no depende de la D&A informada."
    ]
    panel = load_panel(conn, ticker, "annual")
    idx = len(panel.periods) - 1
    period = panel.periods[idx]
    revenue = panel.get("revenue", idx)
    ocf = panel.get("operating_cash_flow", idx)
    capex = panel.get("capex", idx)
    if ocf is None or capex is None:
        raise ValuationUnsupported(
            "Faltan flujo operacional o CAPEX del último período: no se puede construir "
            "el FCFF observado."
        )

    tax_rate, tax_note = _tax_rate(panel)
    if tax_rate is None:
        tax_rate = DEFAULT_TAX
        tax_kind = "assumption_default"
        tax_note = "Se usa la tasa corporativa de referencia en Chile (27%). Confirmar."
    else:
        tax_kind = "computed"

    years = [i for i in range(max(0, idx - 2), idx + 1)
             if _observed_fcff(panel, i, tax_rate) is not None]
    fcff = _mean([_observed_fcff(panel, i, tax_rate) for i in years])
    unclassified = [str(panel.periods[i].fiscal_year) for i in years
                    if panel.get("interest_paid_operating", i) is None
                    or panel.get("other_lt_asset_purchases", i) is None]
    if unclassified:
        warnings.append(
            f"Sin detalle oficial del flujo para {', '.join(unclassified)}: se suman los gastos "
            "financieros y no se restan otros activos de largo plazo. El flujo base puede "
            "estar sobrestimado."
        )
    if fcff <= 0:
        raise ValuationUnsupported(
            f"El FCFF observado promedio de {len(years)} año(s) no es positivo: el flujo "
            "operacional no cubre la inversión. Un DCF de perpetuidad no es aplicable."
        )

    growth_median, growth_obs = _historical_growth(panel)
    growth_source = "ingresos"
    if growth_median is None:
        growth_median, growth_obs = _fcff_growth_history(panel)
        growth_source = "FCFF observado"
    if growth_median is None:
        growth_default = 0.0
        growth_kind = "assumption_default"
        growth_note = "Sin historia suficiente: se asume crecimiento 0% (editable)."
    else:
        growth_default = _clip(growth_median, -0.10, 0.12)
        clipped = " (acotado por prudencia)" if abs(growth_default - growth_median) > 1e-9 else ""
        growth_kind = "computed"
        growth_note = (
            f"Mediana del crecimiento histórico de {growth_source}: "
            + ", ".join(f"{g:.1%}" for g in growth_obs) + clipped + "."
        )

    net_debt, minority = _bridge(panel, idx, warnings)
    associates = 0.0
    if panel.get("long_term_investments", idx):
        warnings.append(
            "Existen inversiones de largo plazo que no se suman automáticamente al valor "
            "del patrimonio para evitar doble conteo; revisar si corresponden a asociadas."
        )

    wacc_inputs, wacc_result, _, snapshot, shares, shares_kind, shares_note, shares_source = (
        _market_and_wacc(conn, ticker, panel, idx, period, tax_rate, tax_kind, warnings)
    )
    if shares is None:
        raise ValuationUnsupported(
            "No se dispone de acciones en circulación verificables; el valor por acción "
            "no es calculable."
        )
    terminal_growth = _terminal_growth(wacc_result.wacc, warnings, panel.currency or "CLP")

    assumptions = {
        "base_fcff": Assumption(
            value=fcff, unit="currency", kind="computed",
            source=f"Estado de flujo {period.fiscal_year}",
            as_of=period.end_date,
            rationale=(
                f"Promedio de {len(years)} año(s): flujo operacional − CAPEX − otros activos "
                "de largo plazo − arriendos (pago e interés, si están informados) "
                "+ intereses de la deuda pagados en operación × (1 − tasa), "
                f"con tasa {tax_rate:.1%}. {tax_note}"
            ),
        ),
        "fcff_growth": Assumption(value=growth_default, unit="%", kind=growth_kind,
                                  source="Estados financieros históricos" if growth_kind == "computed" else None,
                                  as_of=period.end_date, rationale=growth_note),
        "tax_rate": Assumption(value=tax_rate, unit="%", kind=tax_kind,
                               source="Estado de resultados" if tax_kind == "computed" else None,
                               as_of=period.end_date, rationale=tax_note),
        "wacc": Assumption(value=wacc_result.wacc, unit="%", kind="computed",
                           source="CAPM + estructura de capital", as_of=period.end_date,
                           rationale="Construido con los componentes del bloque WACC."),
        "terminal_growth": Assumption(value=terminal_growth, unit="%", kind="assumption_default",
                                      source=None, as_of=period.end_date,
                                      rationale="Crecimiento perpetuo nominal; editable."),
        "net_debt": Assumption(value=net_debt, unit="currency", kind="computed",
                               source=f"Balance {period.fiscal_year}", as_of=period.end_date,
                               rationale="Deuda financiera total menos caja y equivalentes."),
        "minority_interest": Assumption(value=minority, unit="currency", kind="observed",
                                        source=f"Balance {period.fiscal_year}", as_of=period.end_date,
                                        rationale="Participación no controladora del balance."),
        "associates": Assumption(value=associates, unit="currency", kind="assumption_default",
                                 source=None, as_of=period.end_date,
                                 rationale="No se suman asociadas automáticamente (evita doble conteo)."),
        "shares_outstanding": Assumption(value=shares, unit="shares", kind=shares_kind,
                                         source=shares_source,
                                         as_of=period.end_date if shares_kind != "observed" else None,
                                         rationale=shares_note),
    }

    inputs = DCFInputs(
        model="fcff_direct",
        currency=panel.currency or "CLP",
        base_year=period.fiscal_year,
        base_revenue=revenue or 0.0,
        base_fcff=fcff,
        projection_years=DEFAULT_DCF_HORIZON,
        revenue_growth=[growth_default],
        ebitda_margin=[0.0],
        da_pct_revenue=[0.0],
        capex_pct_revenue=[0.0],
        nwc_pct_revenue=[0.0],
        tax_rate=tax_rate,
        wacc=wacc_result.wacc,
        terminal_growth=terminal_growth,
        net_debt=net_debt,
        minority_interest=minority,
        associates=associates,
        shares_outstanding=shares,
        assumptions=assumptions,
    )
    return inputs, wacc_inputs, wacc_result, warnings


# ---------------------------------------------------------------------------
# Overrides del usuario
# ---------------------------------------------------------------------------
_USER_FIELDS = {
    "revenue_growth": ("%", "Crecimiento de ingresos ingresado por el usuario."),
    "ebitda_margin": ("%", "Margen EBITDA ingresado por el usuario."),
    "da_pct_revenue": ("%", "D&A sobre ingresos ingresado por el usuario."),
    "capex_pct_revenue": ("%", "CAPEX sobre ingresos ingresado por el usuario."),
    "nwc_pct_revenue": ("%", "Capital de trabajo sobre ingresos ingresado por el usuario."),
    "tax_rate": ("%", "Tasa de impuestos ingresada por el usuario."),
    "wacc": ("%", "WACC ingresado directamente por el usuario."),
    "terminal_growth": ("%", "Crecimiento perpetuo ingresado por el usuario."),
    "exit_ev_ebitda": ("x", "Múltiplo de salida EV/EBITDA ingresado por el usuario."),
    "net_debt": ("currency", "Deuda neta ingresada por el usuario."),
    "shares_outstanding": ("shares", "Acciones en circulación ingresadas por el usuario."),
}

_WACC_FIELDS = ("risk_free_rate", "equity_risk_premium", "beta", "cost_of_debt",
                "tax_rate", "equity_weight", "debt_weight", "country_risk_premium")


def apply_overrides(
    inputs: DCFInputs,
    wacc_inputs: WACCInputs,
    overrides: dict[str, float | None] | None,
    wacc_overrides: dict[str, float | None] | None = None,
) -> tuple[DCFInputs, WACCResult, list[str]]:
    warnings: list[str] = []
    clone = inputs.model_copy(deep=True)
    assumptions = dict(clone.assumptions)
    overrides = overrides or {}
    wacc_overrides = wacc_overrides or {}
    years = overrides.get("projection_years")
    if years is not None and not 1 <= float(years) <= 30:
        raise ValueError("El horizonte de proyección debe estar entre 1 y 30 años.")

    for key, value in overrides.items():
        if value is None:
            continue
        if key in _USER_FIELDS:
            unit, rationale = _USER_FIELDS[key]
            assumptions[key] = Assumption(value=float(value), unit=unit, kind="user_input",
                                          source="Entrada del usuario", rationale=rationale)
        if key == "revenue_growth":
            clone.revenue_growth = [float(value)]
        elif key == "ebitda_margin":
            clone.ebitda_margin = [float(value)]
        elif key == "da_pct_revenue":
            clone.da_pct_revenue = [float(value)]
        elif key == "capex_pct_revenue":
            clone.capex_pct_revenue = [float(value)]
        elif key == "nwc_pct_revenue":
            clone.nwc_pct_revenue = [float(value)]
        elif key == "tax_rate":
            clone.tax_rate = float(value)
        elif key == "wacc":
            clone.wacc = float(value)
            assumptions["wacc"] = Assumption(value=float(value), unit="%", kind="user_input",
                                             source="Entrada del usuario",
                                             rationale="WACC definido directamente por el usuario.")
        elif key == "terminal_growth":
            clone.terminal_growth = float(value)
        elif key == "net_debt":
            clone.net_debt = float(value)
        elif key == "shares_outstanding":
            clone.shares_outstanding = float(value)
        elif key == "projection_years":
            clone.projection_years = int(value)
        elif key == "exit_ev_ebitda":
            clone.exit_ev_ebitda = float(value)
        elif key == "terminal_method" and isinstance(value, str):
            clone.terminal_method = "exit_multiple" if value == "exit_multiple" else "gordon"

    changed = False
    for key, value in wacc_overrides.items():
        if value is None or key not in _WACC_FIELDS:
            continue
        param = getattr(wacc_inputs, key, None)
        if param is None:
            continue
        param.value = float(value)
        param.kind = "user_input"  # type: ignore[assignment]
        param.source = "Entrada del usuario"
        changed = True

    result = compute_wacc(wacc_inputs)
    if changed and "wacc" not in overrides:
        if result.wacc is None:
            raise ValueError("El WACC no pudo recalcularse con los parámetros ingresados.")
        clone.wacc = result.wacc
        assumptions["wacc"] = Assumption(
            value=result.wacc, unit="%", kind="computed",
            source="Recalculado con parámetros del usuario",
            rationale="WACC recalculado tras modificar sus componentes.",
        )
    clone.assumptions = assumptions
    warnings.extend(result.warnings)
    return clone, result, warnings


# ---------------------------------------------------------------------------
# API de alto nivel
# ---------------------------------------------------------------------------
def resolved_inputs(
    conn: sqlite3.Connection,
    ticker: str,
    overrides: dict | None = None,
    wacc_overrides: dict | None = None,
) -> tuple[DCFInputs, WACCResult, list[str]]:
    inputs, wacc_inputs, _, warnings = build_default_inputs(conn, ticker)
    resolved, wacc_result, extra = apply_overrides(inputs, wacc_inputs, overrides, wacc_overrides)
    warnings.extend(extra)
    return resolved, wacc_result, warnings


def _value_range(
    conn: sqlite3.Connection, ticker: str, inputs: DCFInputs
) -> tuple[float | None, float | None]:
    """Mueve el WACC ±1 punto y, en el modelo por drivers, el margen entre el
    peor y el mejor de los últimos 3 años (de a uno por vez)."""
    changes: list[dict] = [{"wacc": inputs.wacc + 0.01}]
    if inputs.wacc - 0.01 > inputs.terminal_growth + 0.005:
        changes.append({"wacc": inputs.wacc - 0.01})
    if inputs.model == "driver":
        panel = load_panel(conn, ticker, "annual")
        margins = []
        for i in range(len(panel.periods)):
            revenue, ebitda = panel.get("revenue", i), panel.get("ebitda", i)
            if revenue and ebitda is not None:
                lease = (panel.get("lease_payments", i) or 0) + (panel.get("lease_interest", i) or 0)
                margins.append((ebitda - lease) / revenue)
        if margins[-3:]:
            changes += [{"ebitda_margin": [m]} for m in (min(margins[-3:]), max(margins[-3:]))]
    values = [run_dcf(inputs.model_copy(update=c)).value_per_share for c in changes]
    known = [v for v in values if v is not None]
    return (None if None in values else min(known)), (max(known) if known else None)


def value_ticker(
    conn: sqlite3.Connection,
    ticker: str,
    overrides: dict | None = None,
    wacc_overrides: dict | None = None,
    *,
    save: bool = False,
) -> tuple[DCFResult, WACCResult, list[str]]:
    inputs, wacc_result, warnings = resolved_inputs(conn, ticker, overrides, wacc_overrides)
    result = run_dcf(inputs, ticker=ticker,
                     current_price=_price_in_currency(conn, ticker, inputs.currency))
    fiscal_end = load_panel(conn, ticker, "annual").periods[-1].end_date
    warnings.append(f"Fecha de valorización: {fiscal_end:%d-%m-%Y} (cierre de estados financieros); "
                    "el valor se refiere a esa fecha.")
    if result.current_price is not None and (fx := _fx_note(conn, inputs.currency)):
        warnings.append(fx)
    gap = date_gap_note(_price_date(conn, ticker), fiscal_end)
    if gap:
        result.upside = None
        warnings.append(gap)
    tax = wacc_result.components["tax_rate"]
    if tax is not None and tax > 0.35:
        warnings.append(f"Tasa impositiva de {tax:.1%}: tasa efectiva de un año, conservada sin normalizar "
                        "(37%–51% en los últimos cuatro ejercicios). Limitación visible.")
    # "Cifra orientativa" solo si hay una cifra; sin valor no se contradice a sí misma.
    general = [GENERAL] if result.value_per_share is not None else []
    result.checks += [DCFCheck(code="review_note", level="warning", message=m)
                      for m in [*_review_notes(conn, ticker), *general]]
    result.low, result.high = _value_range(conn, ticker, inputs)
    result.level = confidence(ticker, load_panel(conn, ticker, "annual").periods[-1].fiscal_year,
                              result.current_price, result.low, result.high)
    if result.value_per_share is None:
        result.level = "sin_valorizacion"
    if save:
        repo.save_valuation(conn, ticker, "dcf_fcff", inputs.currency,
                            inputs.model_dump(mode="json"), result.model_dump(mode="json"))
    return result, wacc_result, warnings


def sensitivity_for(
    conn: sqlite3.Connection,
    ticker: str,
    overrides: dict | None = None,
    wacc_overrides: dict | None = None,
    *,
    matrix: str = "wacc_g",
) -> list[SensitivityMatrix]:
    inputs, _, _ = resolved_inputs(conn, ticker, overrides, wacc_overrides)
    price = _price_in_currency(conn, ticker, inputs.currency)
    wacc_values = _spread(inputs.wacc, 0.02, 5, floor=0.01)
    g_values = _spread(inputs.terminal_growth, 0.01, 5, floor=-0.05)
    margin_values = _spread(inputs.ebitda_margin[0], 0.02, 5, floor=0.0, ceil=0.80)
    growth_values = _spread(inputs.revenue_growth[0], 0.03, 5, floor=-0.20, ceil=0.60)

    matrices: list[SensitivityMatrix] = []
    if matrix in ("wacc_g", "all"):
        safe_g = [v for v in g_values if v < min(wacc_values) - 0.005] or g_values
        matrices.append(two_way(inputs, "wacc", "terminal_growth", wacc_values, safe_g,
                                current_price=price))
    has_margin = inputs.model == "driver"
    if has_margin and matrix in ("wacc_margin", "all"):
        matrices.append(two_way(inputs, "wacc", "ebitda_margin", wacc_values, margin_values,
                                current_price=price))
    if has_margin and matrix in ("growth_margin", "all"):
        matrices.append(two_way(inputs, "revenue_growth", "ebitda_margin", growth_values,
                                margin_values, current_price=price))
    return matrices


def _spread(center: float, step: float, n: int, *, floor: float | None = None,
            ceil: float | None = None) -> list[float]:
    half = (n - 1) // 2
    values = [center + step * (i - half) for i in range(n)]
    if floor is not None:
        values = [max(v, floor) for v in values]
    if ceil is not None:
        values = [min(v, ceil) for v in values]
    return sorted({round(v, 6) for v in values})


def scenario_set(
    conn: sqlite3.Connection,
    ticker: str,
    overrides: dict | None = None,
    wacc_overrides: dict | None = None,
) -> ScenarioSet:
    inputs, _, _ = resolved_inputs(conn, ticker, overrides, wacc_overrides)
    return build_scenarios(inputs, current_price=_price_in_currency(conn, ticker, inputs.currency))


def multiples_for(
    conn: sqlite3.Connection, ticker: str
) -> tuple[list[MultipleOut], dict, list[str]]:
    notes: list[str] = []
    panel = load_panel(conn, ticker, "annual")
    if panel.is_empty():
        return [], {}, ["Sin estados financieros cargados."]
    idx = len(panel.periods) - 1
    snapshot = market_snapshot_for(conn, ticker)
    if snapshot.market_cap_note:
        notes.append(snapshot.market_cap_note)
    fx = _fx_to_currency(conn, panel.currency)
    market_cap_reporting = None
    if snapshot.market_cap is not None and fx:
        market_cap_reporting = snapshot.market_cap / fx
    elif snapshot.market_cap is not None:
        notes.append("No se pudo convertir la capitalización a la moneda de reporte (falta USD/CLP).")

    ebitda, ebitda_source = _ebitda_and_source(panel, idx)
    net_debt = panel.get("net_debt", idx)
    minority = panel.get("minority_interest_bs", idx) or 0.0
    net_income = panel.get("net_income_parent", idx) or panel.get("net_income", idx)
    equity = panel.get("equity_parent", idx)

    multiples = market_analytics.compute_multiples(
        market_cap=market_cap_reporting,
        net_debt=net_debt,
        minority_interest=minority,
        net_income=net_income,
        equity=equity,
        ebitda=ebitda,
        ebit=panel.get("ebit", idx),
        currency=panel.currency,
    )
    inputs = {
        "market_cap": market_cap_reporting,
        "as_of": snapshot.as_of.isoformat() if snapshot.as_of else None,
        "price": snapshot.price,
        "currency": panel.currency,
        "net_debt": net_debt,
        "net_income": net_income,
        "equity": equity,
        "ebitda": ebitda,
        "ebitda_source": ebitda_source,
        "shares_outstanding": snapshot.shares_outstanding,
    }
    if ebitda_source == "derivado":
        notes.append("El EBITDA usado para EV/EBITDA fue derivado (EBIT + D&A).")
    return multiples, inputs, notes

"""Análisis de mercado: retornos, volatilidad, beta y múltiplos.

Limitación documentada: Yahoo no publica el IPSA (``^IPSA`` aparece como
delisted). Por lo tanto el benchmark que usa la plataforma es un **índice
propio equiponderado** construido con los precios de las empresas del catálogo.
Se etiqueta explícitamente como proxy y nunca se presenta como IPSA oficial.
La beta calculada contra ese proxy es una referencia, no la beta oficial.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

from app.domain.enums import MetricStatus
from app.domain.models import MarketSnapshot, MultipleOut, ReturnStats

TRADING_DAYS = 252
BENCHMARK_NAME = "Índice propio equiponderado (proxy del IPSA, no oficial)"


# ---------------------------------------------------------------------------
# Benchmark
# ---------------------------------------------------------------------------
def build_equal_weight_index(prices: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Construye un índice equiponderado con retornos diarios disponibles.

    Solo se usan tickers con al menos 60 observaciones. El índice se rebalancea
    implícitamente cada día (promedio simple de retornos disponibles), de modo
    que la entrada y salida de constituyentes no genera saltos artificiales.
    """
    returns: list[pd.Series] = []
    for ticker, frame in prices.items():
        if frame is None or frame.empty or "adj_close" not in frame.columns:
            continue
        series = frame["adj_close"].dropna()
        if len(series) < 60:
            continue
        returns.append(series.pct_change().rename(ticker))
    if not returns:
        return pd.DataFrame(columns=["level", "constituents"])

    matrix = pd.concat(returns, axis=1).sort_index()
    mean_returns = matrix.mean(axis=1, skipna=True)
    level = (1.0 + mean_returns.fillna(0.0)).cumprod() * 100.0
    constituents = matrix.notna().sum(axis=1)
    return pd.DataFrame({"level": level, "constituents": constituents})


# ---------------------------------------------------------------------------
# Estadísticas de retorno
# ---------------------------------------------------------------------------
def _window(series: pd.Series, days: int) -> pd.Series:
    cutoff = series.index.max() - pd.Timedelta(days=days)
    return series[series.index >= cutoff]


def return_stats(series: pd.Series, window_days: int, label: str,
                 risk_free: float | None = None) -> ReturnStats:
    clean = series.dropna()
    if clean.empty:
        return ReturnStats(window=label, days=window_days)
    windowed = _window(clean, window_days)
    if len(windowed) < 2:
        return ReturnStats(window=label, days=window_days, observations=len(windowed))

    total = float(windowed.iloc[-1] / windowed.iloc[0] - 1.0)
    elapsed_days = max((windowed.index[-1] - windowed.index[0]).days, 1)
    annualized = (1.0 + total) ** (365.0 / elapsed_days) - 1.0 if total > -1 else None
    daily = windowed.pct_change().dropna()
    volatility = float(daily.std(ddof=1) * np.sqrt(TRADING_DAYS)) if len(daily) > 2 else None
    running_max = windowed.cummax()
    drawdown = (windowed / running_max - 1.0).min()
    sharpe = None
    if annualized is not None and volatility and volatility > 0:
        rf = risk_free if risk_free is not None else 0.0
        sharpe = (annualized - rf) / volatility
    return ReturnStats(
        window=label,
        days=elapsed_days,
        total_return=total * 100.0,
        annualized_return=None if annualized is None else annualized * 100.0,
        annualized_volatility=None if volatility is None else volatility * 100.0,
        max_drawdown=float(drawdown) * 100.0,
        sharpe=sharpe,
        observations=len(windowed),
    )


def return_table(series: pd.Series, risk_free: float | None = None) -> list[ReturnStats]:
    windows = [(30, "1 mes"), (90, "3 meses"), (180, "6 meses"), (365, "1 año"),
               (1095, "3 años"), (1825, "5 años")]
    return [return_stats(series, days, label, risk_free) for days, label in windows]


def beta(stock: pd.Series, benchmark: pd.Series, window_days: int = 1825) -> dict:
    # primero las fechas comunes: así ambos retornos cubren exactamente el mismo intervalo
    levels = pd.concat([stock.rename("s"), benchmark.rename("b")], axis=1).dropna()
    joined = levels.pct_change().dropna()
    if len(joined) > 2:
        cutoff = joined.index.max() - pd.Timedelta(days=window_days)
        joined = joined[joined.index >= cutoff]
    if len(joined) < 60:
        return {
            "beta": None, "observations": int(len(joined)), "r_squared": None,
            "status": MetricStatus.INSUFFICIENT_DATA,
            "reason": "Menos de 60 observaciones diarias en común con el benchmark.",
        }
    x = joined["b"].to_numpy(dtype=float)
    y = joined["s"].to_numpy(dtype=float)
    var = float(np.var(x, ddof=1))
    if var == 0:
        return {
            "beta": None, "observations": int(len(joined)), "r_squared": None,
            "status": MetricStatus.UNDEFINED,
            "reason": "El benchmark no tiene varianza en la ventana.",
        }
    cov = float(np.cov(x, y, ddof=1)[0, 1])
    slope = cov / var
    correlation = float(np.corrcoef(x, y)[0, 1])
    return {
        "beta": slope,
        "start": joined.index.min().date().isoformat(),
        "end": joined.index.max().date().isoformat(),
        "observations": int(len(joined)),
        "r_squared": correlation ** 2,
        "status": MetricStatus.OK,
        "reason": None,
    }


# ---------------------------------------------------------------------------
# Snapshot de mercado
# ---------------------------------------------------------------------------
def snapshot(
    ticker: str,
    prices: pd.DataFrame,
    *,
    quote: dict | None = None,
    fx_cpl_usd: float | None = None,
    source: str = "yahoo_finance",
    retrieved_at: str | None = None,
    bench_series: pd.Series | None = None,
    dividends_paid: float | None = None,
    reporting_currency: str | None = None,
) -> MarketSnapshot:
    if prices is None or prices.empty:
        return MarketSnapshot(ticker=ticker, source=source, retrieved_at=retrieved_at)

    last_date = prices.index.max().date()
    price = float(prices["close"].dropna().iloc[-1])
    quote_currency = (quote or {}).get("currency") or "CLP"

    window_52w = prices[prices.index >= prices.index.max() - pd.Timedelta(days=365)]
    high = float(window_52w["high"].max()) if "high" in window_52w else None
    low = float(window_52w["low"].min()) if "low" in window_52w else None
    volume_avg = float(prices["volume"].tail(30).mean()) if "volume" in prices else None

    shares = (quote or {}).get("shares_outstanding")
    market_cap = (quote or {}).get("market_cap")
    if market_cap is None and shares:
        market_cap = shares * price

    beta_value = None
    beta_note = None
    result: dict = {}
    bench_name = None if bench_series is None else str(bench_series.name or BENCHMARK_NAME)
    if bench_series is not None and not bench_series.empty:
        result = beta(prices["adj_close"] if "adj_close" in prices else prices["close"], bench_series)
        beta_value = result["beta"]
        if result["status"] != MetricStatus.OK:
            beta_note = result.get("reason")
        else:
            beta_note = (
                f"Beta individual de la acción contra {bench_name}: {result['observations']} "
                f"retornos diarios entre {result['start']} y {result['end']}; "
                f"R² = {result['r_squared']:.3f}."
            )

    div_yield = None
    if dividends_paid and market_cap and market_cap > 0:
        report_cap = market_cap
        if reporting_currency and quote_currency != reporting_currency and fx_cpl_usd:
            report_cap = market_cap / fx_cpl_usd
        div_yield = dividends_paid / report_cap * 100.0

    return MarketSnapshot(
        ticker=ticker,
        as_of=last_date,
        price=price,
        currency=quote_currency,
        market_cap=market_cap,
        shares_outstanding=shares,
        week52_high=high,
        week52_low=low,
        volume_avg_30d=volume_avg,
        beta=beta_value,
        beta_benchmark=bench_name,
        beta_note=beta_note,
        beta_r_squared=result.get("r_squared"),
        beta_observations=result.get("observations"),
        beta_start=result.get("start"),
        beta_end=result.get("end"),
        beta_frequency="diaria" if result else None,
        dividend_yield=div_yield,
        source=source,
        source_url=f"https://finance.yahoo.com/quote/{ticker}",
        retrieved_at=retrieved_at,
        stale_days=(date.today() - last_date).days,
    )


# ---------------------------------------------------------------------------
# Múltiplos
# ---------------------------------------------------------------------------
def compute_multiples(
    *,
    market_cap: float | None,
    net_debt: float | None,
    minority_interest: float | None,
    net_income: float | None,
    equity: float | None,
    ebitda: float | None,
    ebit: float | None,
    currency: str | None,
) -> list[MultipleOut]:
    def build(key: str, label: str, numerator: float | None, denominator: float | None,
              unit_scale: float = 1.0) -> MultipleOut:
        if numerator is None or denominator is None:
            return MultipleOut(
                key=key, label=label, status=MetricStatus.INSUFFICIENT_DATA,
                reason="Faltan datos de mercado o financieros para el cálculo.",
                inputs={"numerator": numerator, "denominator": denominator},
            )
        if denominator <= 0:
            return MultipleOut(
                key=key, label=label, status=MetricStatus.UNDEFINED,
                reason="Denominador menor o igual a cero: el múltiplo no es interpretable "
                       "(utilidad o EBITDA negativos).",
                inputs={"numerator": numerator, "denominator": denominator},
            )
        return MultipleOut(
            key=key, label=label, value=numerator / denominator * unit_scale,
            basis="current",
            inputs={"numerator": numerator, "denominator": denominator},
        )

    ev = None
    if market_cap is not None and net_debt is not None:
        ev = market_cap + net_debt + (minority_interest or 0.0)

    return [
        build("pe", "P/E", market_cap, net_income),
        build("pb", "P/B", market_cap, equity),
        build("ev_ebitda", "EV/EBITDA", ev, ebitda),
        build("ev_ebit", "EV/EBIT", ev, ebit),
        build("ev_sales", "EV/Ventas", ev, None),
    ]

"""Proveedor Yahoo Finance (mercado y estados financieros complementarios).

Advertencias de uso, documentadas en ``docs/FUENTES.md``:

* Yahoo Finance **no es una fuente oficial**. Se usa como complemento de
  mercado y como respaldo para estados financieros cuando la CMF no está
  configurada.
* La cobertura de estados financieros observada para emisores chilenos es de
  4 a 5 períodos anuales y ~5 trimestres, no de 10 años.
* El símbolo ``^IPSA`` no está disponible en Yahoo (delisted), por lo que el
  benchmark debe construirse internamente (ver ``analytics/market.py``).
* La moneda de presentación la informa el proveedor; puede diferir de la
  moneda legal del emisor (caso Enel Chile). El sistema registra la moneda
  reportada y advierte la inconsistencia.

Los errores se encapsulan en ``ProviderError``; nunca se devuelven datos
inventados ni ceros de relleno.
"""

from __future__ import annotations

import contextlib
import io
import time
from typing import Any

import pandas as pd
import yfinance as yf

from app.core.config import YAHOO_DELAY_SECONDS
from app.providers.base import (
    PriceSeries,
    ProviderError,
    ProviderStatus,
    RawPeriod,
    RawStatements,
    utc_now,
)

ANNUAL_URL = "https://finance.yahoo.com/quote/{symbol}/financials"
QUARTERLY_URL = "https://finance.yahoo.com/quote/{symbol}/financials?frequency=quarterly"

_FRAME_ATTRS: dict[str, tuple[str, ...]] = {
    "IS": ("financials", "income_stmt"),
    "BS": ("balance_sheet",),
    "CF": ("cashflow",),
}
_QUARTERLY_ATTRS: dict[str, tuple[str, ...]] = {
    "IS": ("quarterly_financials", "quarterly_income_stmt"),
    "BS": ("quarterly_balance_sheet",),
    "CF": ("quarterly_cashflow",),
}


def _quiet(fn):
    """Ejecuta una llamada de yfinance silenciando su salida a stderr."""
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        return fn()


class YahooFinanceProvider:
    name = "yahoo_finance"
    label = "Yahoo Finance"
    kind = "market"
    docs_url = "https://finance.yahoo.com"

    def status(self) -> ProviderStatus:
        try:
            ok = _quiet(lambda: bool(yf.Ticker("CHILE.SN").history(period="5d").shape[0]))
            return ProviderStatus(
                name=self.name,
                label=self.label,
                available=ok,
                kind=self.kind,
                requires_credentials=False,
                reason=None if ok else "Sin respuesta para un ticker de prueba.",
                docs_url=self.docs_url,
            )
        except Exception as exc:  # pragma: no cover - depende de red
            return ProviderStatus(
                name=self.name,
                label=self.label,
                available=False,
                kind=self.kind,
                reason=f"Error de conexión: {exc}",
                docs_url=self.docs_url,
            )

    # ------------------------------------------------------------------
    # Estados financieros
    # ------------------------------------------------------------------
    def fetch_statements(self, ticker: str, period_type: str = "annual") -> RawStatements:
        quarterly = period_type == "quarterly"
        attrs = _QUARTERLY_ATTRS if quarterly else _FRAME_ATTRS
        source_url = QUARTERLY_URL.format(symbol=ticker) if quarterly else ANNUAL_URL.format(symbol=ticker)

        frames: dict[str, pd.DataFrame] = {}
        last_error: Exception | None = None
        for attempt in range(3):
            frames = {}
            for statement, attr_names in attrs.items():
                try:
                    raw = self._ticker(ticker)
                    frame = None
                    for attr in attr_names:
                        candidate = _quiet(lambda a=attr, t=raw: getattr(t, a, None))
                        if isinstance(candidate, pd.DataFrame) and not candidate.empty:
                            frame = candidate
                            break
                    if frame is not None:
                        frames[statement] = frame
                except Exception as exc:  # noqa: BLE001
                    last_error = exc
            if frames:
                break
            time.sleep(1.5 * (attempt + 1))

        if not frames:
            raise ProviderError(
                self.name,
                f"Sin estados financieros para {ticker}. Última causa: {last_error}",
            )

        currency = self._safe_currency(ticker)
        periods = self._frames_to_periods(frames, quarterly, currency)
        if not periods:
            raise ProviderError(self.name, f"Estados financieros vacíos para {ticker}.")

        notes = [
            "Datos complementarios de Yahoo Finance; para cifras auditadas usar CMF.",
            f"Moneda informada por el proveedor: {currency or 'no informada'}.",
        ]
        return RawStatements(
            ticker=ticker,
            provider=self.name,
            source_url=source_url,
            retrieved_at=utc_now(),
            periods=periods,
            notes=notes,
        )

    def _ticker(self, ticker: str) -> yf.Ticker:
        time.sleep(YAHOO_DELAY_SECONDS)
        return yf.Ticker(ticker)

    def _safe_currency(self, ticker: str) -> str | None:
        try:
            info = _quiet(lambda: self._ticker(ticker).info)
            return info.get("financialCurrency") or info.get("currency")
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _frames_to_periods(
        frames: dict[str, pd.DataFrame], quarterly: bool, currency: str | None
    ) -> list[RawPeriod]:
        # Unión de todas las columnas (fechas de cierre) presentes en los estados.
        all_dates: set[pd.Timestamp] = set()
        for frame in frames.values():
            for col in frame.columns:
                ts = pd.Timestamp(col)
                if pd.notna(ts):
                    all_dates.add(ts.normalize())

        periods: list[RawPeriod] = []
        for ts in sorted(all_dates):
            year, quarter = ts.year, (ts.month - 1) // 3 + 1
            fiscal_period = f"Q{quarter}" if quarterly else "FY"
            labels: dict[str, float | None] = {}
            for statement, frame in frames.items():
                for label in frame.index:
                    try:
                        value = frame.loc[label, ts]
                    except KeyError:
                        continue
                    if isinstance(value, pd.Series):
                        value = value.dropna().iloc[0] if value.notna().any() else None
                    if value is None or pd.isna(value):
                        continue
                    labels[str(label)] = float(value)
            if labels:
                periods.append(
                    RawPeriod(
                        end_date=ts.date().isoformat(),
                        fiscal_year=year,
                        fiscal_period=fiscal_period,
                        currency=currency,
                        labels=labels,
                        raw_frames=frames,
                    )
                )
        return periods

    # ------------------------------------------------------------------
    # Perfil
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Precios
    # ------------------------------------------------------------------
    def fetch_prices(self, ticker: str, period: str = "10y") -> PriceSeries:
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                raw = self._ticker(ticker)
                frame = _quiet(
                    lambda: raw.history(period=period, auto_adjust=False, actions=False)
                )
                if frame is None or frame.empty:
                    raise ProviderError(self.name, f"Sin precios para {ticker}.")
                frame = frame.rename(
                    columns={
                        "Open": "open",
                        "High": "high",
                        "Low": "low",
                        "Close": "close",
                        "Adj Close": "adj_close",
                        "Volume": "volume",
                    }
                )
                keep = [c for c in ("open", "high", "low", "close", "adj_close", "volume") if c in frame.columns]
                frame = frame[keep].copy()
                if "adj_close" not in frame.columns:
                    frame["adj_close"] = frame["close"]
                frame.index = pd.to_datetime(frame.index).tz_localize(None).normalize()
                frame.index.name = "date"
                return PriceSeries(
                    ticker=ticker,
                    frame=frame,
                    source=self.name,
                    source_url=f"https://finance.yahoo.com/quote/{ticker}/history",
                    retrieved_at=utc_now(),
                    notes=["Precios de cierre de Yahoo Finance; pueden diferir del cierre oficial de la Bolsa de Santiago."],
                )
            except ProviderError:
                raise
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                time.sleep(1.5 * (attempt + 1))
        raise ProviderError(self.name, f"No se pudieron obtener precios de {ticker}: {last_error}")

    def fetch_quote(self, ticker: str) -> dict[str, Any]:
        try:
            raw = self._ticker(ticker)
            info = _quiet(lambda: raw.info)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(self.name, f"No se pudo obtener la cotización de {ticker}: {exc}") from exc
        return {
            "price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "previous_close": info.get("previousClose") or info.get("regularMarketPreviousClose"),
            "currency": info.get("currency"),
            "market_cap": info.get("marketCap"),
            "shares_outstanding": info.get("sharesOutstanding"),
            "fifty_two_week_high": info.get("fiftyTwoWeekHigh"),
            "fifty_two_week_low": info.get("fiftyTwoWeekLow"),
            "average_volume": info.get("averageVolume"),
            "dividend_yield": info.get("dividendYield"),
            "beta": info.get("beta"),
            "trailing_pe": info.get("trailingPE"),
            "price_to_book": info.get("priceToBook"),
            "enterprise_value": info.get("enterpriseValue"),
            "exchange": info.get("exchange"),
            "quote_type": info.get("quoteType"),
        }

"""Pipeline de ingesta: descarga, normaliza, valida y persiste.

Cada ejecución queda auditada en ``ingest_runs`` con estado, cantidad de
registros, mensaje y validaciones. Si un proveedor falla, el error se registra
y la plataforma conserva los datos anteriores marcando la antigüedad.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timezone

from app.domain.catalog import COMPANIES, CompanySeed, BY_TICKER
from app.domain.enums import DataStatus, IssueLevel, PeriodType
from app.ingest.normalize import _map_labels, normalize_period
from app.providers.base import ProviderError, utc_now
from app.providers.cmf import CMFProvider
from app.providers.macro_mindicador import MindicadorProvider
from app.providers.yahoo import YahooFinanceProvider
from app.storage import repository as repo


def seed_catalog(conn: sqlite3.Connection) -> int:
    now = utc_now()
    for seed in COMPANIES:
        repo.upsert_company(conn, _company_payload(seed, now))
    return len(COMPANIES)


def _company_payload(seed: CompanySeed, now: str) -> dict:
    return {
        "ticker": seed.ticker,
        "name": seed.name,
        "legal_name": seed.legal_name,
        "rut": seed.rut,
        "rut_verified": seed.rut_verified,
        "rut_source": seed.rut_source,
        "sector": seed.sector,
        "industry": seed.industry,
        "industry_group": seed.industry_group,
        "exchange": seed.exchange,
        "reporting_currency": seed.reporting_currency,
        "website": seed.website,
        "is_financial": seed.is_financial,
        "description": seed.description,
        "notes": list(seed.notes),
        "catalog_source": "catalogo_manual_con_fuentes",
        "updated_at": now,
    }


# ---------------------------------------------------------------------------
# Estados financieros
# ---------------------------------------------------------------------------
def _save_period(
    conn: sqlite3.Connection, raw, *, ticker: str, provider_name: str,
    source_url: str | None, retrieved_at: str, period_type: PeriodType, currency: str | None,
) -> list:
    """Guarda un período sin perder lo ya cargado.

    Una partida guardada se conserva si la carga nueva no la trae, o si vino de
    una importación manual y la nueva es automática. Las derivadas se recalculan.
    """
    stored_currency, stored = repo.stored_period(
        conn, ticker, period_type.value, raw.fiscal_year, raw.fiscal_period)
    seed = BY_TICKER.get(ticker)
    currency = currency or stored_currency or (seed.reporting_currency if seed else None)
    if stored_currency and currency != stored_currency:
        raise ValueError(
            f"{ticker} {raw.fiscal_year} {raw.fiscal_period}: la moneda {currency} no coincide "
            f"con la ya guardada ({stored_currency}); no se mezclan.")
    incoming = _map_labels(raw)
    keep = {
        item: fact for item, fact in stored.items()
        if fact.value is not None and not fact.is_derived
        and (item not in incoming
             or (fact.source == "manual_import" and provider_name != "manual_import"))
    }
    raw = replace(raw, labels={**raw.labels, **{k: f.value for k, f in keep.items()}})
    period, facts, issues = normalize_period(
        raw, ticker=ticker, provider_name=provider_name, source_url=source_url,
        retrieved_at=retrieved_at, period_type=period_type, currency=currency,
    )
    for items in facts.values():
        items.update({k: keep[k] for k in items if k in keep})
    repo.upsert_period(conn, period, facts)
    return issues


def ingest_statements(
    conn: sqlite3.Connection, ticker: str, period_type: str = "annual",
    provider: YahooFinanceProvider | None = None,
) -> dict:
    provider = provider or YahooFinanceProvider()
    started = utc_now()
    dataset = f"statements_{period_type}"
    try:
        raw = provider.fetch_statements(ticker, period_type)
    except ProviderError as exc:
        repo.log_ingest(conn, provider=provider.name, ticker=ticker, dataset=dataset,
                        status="failed", started_at=started, finished_at=utc_now(),
                        message=exc.message)
        raise

    issues: list[dict] = []
    saved = 0
    for raw_period in raw.periods:
        try:
            period_issues = _save_period(
                conn, raw_period, ticker=ticker, provider_name=provider.name,
                source_url=raw.source_url, retrieved_at=raw.retrieved_at,
                period_type=PeriodType(period_type), currency=raw_period.currency,
            )
        except ValueError as exc:
            issues.append({"code": "currency_mismatch", "level": IssueLevel.ERROR.value,
                           "message": str(exc), "ticker": ticker})
            continue
        saved += 1
        issues.extend(i.model_dump(mode="json") for i in period_issues)

    errors = sum(1 for i in issues if i["level"] == IssueLevel.ERROR.value)
    status = "partial" if errors else "ok"
    repo.log_ingest(
        conn, provider=provider.name, ticker=ticker, dataset=dataset, status=status,
        started_at=started, finished_at=utc_now(), records=saved,
        message=f"{saved} períodos guardados; {len(issues)} validaciones.",
        issues=issues,
    )
    return {
        "ticker": ticker, "dataset": dataset, "status": status,
        "periods": saved, "issues": issues,
        "currency": raw.periods[-1].currency if raw.periods else None,
        "source": provider.name,
    }


# ---------------------------------------------------------------------------
# Precios
# ---------------------------------------------------------------------------
def ingest_prices(conn: sqlite3.Connection, ticker: str, period: str = "10y",
                  provider: YahooFinanceProvider | None = None) -> dict:
    provider = provider or YahooFinanceProvider()
    started = utc_now()
    try:
        series = provider.fetch_prices(ticker, period)
        saved = repo.save_prices(conn, ticker, series.frame, series.source)
    except ProviderError as exc:
        repo.log_ingest(conn, provider=provider.name, ticker=ticker, dataset="prices",
                        status="failed", started_at=started, finished_at=utc_now(),
                        message=exc.message)
        raise
    repo.log_ingest(conn, provider=provider.name, ticker=ticker, dataset="prices",
                    status="ok", started_at=started, finished_at=utc_now(), records=saved,
                    message=f"{saved} precios guardados ({period}).")
    return {"ticker": ticker, "records": saved, "first": str(series.frame.index.min().date()),
            "last": str(series.frame.index.max().date())}


# ---------------------------------------------------------------------------
# Macroeconomía
# ---------------------------------------------------------------------------
def ingest_macro(conn: sqlite3.Connection, start: str = "2016-01-01") -> dict:
    """Intenta BCCh (oficial), luego CMF y finalmente el agregador público."""
    from app.providers.bcch import BCChProvider, SERIES as BCCH_SERIES

    retrieved = utc_now()
    results: dict[str, dict] = {}

    providers = []
    bcch = BCChProvider()
    if bcch.status().available:
        providers.append(bcch)
    if CMFProvider().status().available:
        providers.append(CMFProvider())
    providers.append(MindicadorProvider())

    for code in BCCH_SERIES:
        started = utc_now()
        used = None
        for provider in providers:
            try:
                points = provider.fetch_series(code, start=start)
            except Exception as exc:  # noqa: BLE001
                repo.log_ingest(conn, provider=provider.name, ticker=None,
                                dataset=f"macro_{code}", status="failed", started_at=started,
                                finished_at=utc_now(), message=str(exc)[:300])
                continue
            repo.upsert_macro(conn, points, retrieved)
            used = provider.name
            results[code] = {"source": used, "points": len(points),
                             "last": points[-1].date, "value": points[-1].value}
            if code == "dolar":
                repo.upsert_fx(conn, "USDCLP", [(p.date, p.value) for p in points],
                               used, retrieved)
            repo.log_ingest(conn, provider=provider.name, ticker=None,
                            dataset=f"macro_{code}", status="ok", started_at=started,
                            finished_at=utc_now(), records=len(points))
            break
        if used is None:
            results[code] = {"source": None, "points": 0,
                             "error": "Ningún proveedor disponible."}

    return results


# ---------------------------------------------------------------------------
# Importación manual
# ---------------------------------------------------------------------------
def import_manual_file(conn: sqlite3.Connection, path: str, ticker: str | None = None) -> dict:
    from app.providers.manual import ManualStatementProvider

    provider = ManualStatementProvider()
    parsed = provider.parse_csv(path)
    if not parsed.ok:
        return {"status": "rejected", "errors": parsed.errors, "rows": 0}

    by_period: dict[tuple, list[dict]] = {}
    for row in parsed.rows:
        if ticker and row["ticker"] != ticker:
            continue
        key = (row["ticker"], row["period_end"], row["fiscal_year"], row["fiscal_period"],
               row["currency"], row["source"], row["source_url"])
        by_period.setdefault(key, []).append(row)

    saved = 0
    for (tk, period_end, year, fp, currency, source, source_url), rows in by_period.items():
        from app.providers.base import RawPeriod

        labels = {row["item"]: row["value"] for row in rows}
        raw = RawPeriod(end_date=period_end, fiscal_year=year, fiscal_period=fp,
                        currency=currency, labels=labels)
        try:
            _save_period(
                conn, raw, ticker=tk, provider_name=provider.name, source_url=source_url,
                retrieved_at=utc_now(), currency=currency,
                period_type=PeriodType.ANNUAL if fp == "FY" else PeriodType.QUARTERLY,
            )
        except ValueError as exc:
            conn.rollback()
            return {"status": "rejected", "errors": [str(exc)], "rows": 0}
        saved += 1
    return {"status": "ok", "rows": saved, "errors": []}


# ---------------------------------------------------------------------------
# Orquestación
# ---------------------------------------------------------------------------
def ingest_company(conn: sqlite3.Connection, ticker: str, *, prices: bool = True,
                   quarterly: bool = True) -> dict:
    out: dict = {"ticker": ticker, "annual": None, "quarterly": None, "prices": None,
                 "errors": []}
    try:
        out["annual"] = ingest_statements(conn, ticker, "annual")
    except Exception as exc:  # noqa: BLE001
        out["errors"].append(f"annual: {exc}")
    if quarterly:
        try:
            out["quarterly"] = ingest_statements(conn, ticker, "quarterly")
        except Exception as exc:  # noqa: BLE001
            out["errors"].append(f"quarterly: {exc}")
    if prices:
        try:
            out["prices"] = ingest_prices(conn, ticker)
        except Exception as exc:  # noqa: BLE001
            out["errors"].append(f"prices: {exc}")
    return out


def ingest_all(conn: sqlite3.Connection, *, prices: bool = True, quarterly: bool = True,
               include_macro: bool = True) -> dict:
    report: dict = {"companies": [], "macro": None}
    if include_macro:
        report["macro"] = ingest_macro(conn)
    for seed in COMPANIES:
        report["companies"].append(ingest_company(conn, seed.ticker, prices=prices,
                                                  quarterly=quarterly))
    return report


def data_freshness(conn: sqlite3.Connection, ticker: str) -> dict:
    annual = repo.latest_ingest(conn, ticker, "statements_annual")
    prices = repo.latest_ingest(conn, ticker, "prices")
    def age(ts: str | None) -> int | None:
        if not ts:
            return None
        try:
            then = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except ValueError:
            return None
        if then.tzinfo is None:
            then = then.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - then).days
    return {
        "statements_last_update": annual["finished_at"] if annual else None,
        "statements_age_days": age(annual["finished_at"]) if annual else None,
        "statements_source": annual["provider"] if annual else None,
        "prices_last_update": prices["finished_at"] if prices else None,
        "prices_age_days": age(prices["finished_at"]) if prices else None,
    }

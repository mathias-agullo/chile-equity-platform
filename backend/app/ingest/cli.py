"""CLI de administración de datos.

Ejemplos::

    python -m app.ingest.cli init
    python -m app.ingest.cli seed
    python -m app.ingest.cli macro
    python -m app.ingest.cli ingest --tickers all
    python -m app.ingest.cli ingest --tickers CENCOSUD.SN --no-quarterly
    python -m app.ingest.cli status
    python -m app.ingest.cli import --file ../docs/plantillas/eeff_manual.csv
"""

from __future__ import annotations

import argparse
import json
import sys

from app.domain.catalog import COMPANIES, resolve_ticker
from app.ingest import pipeline
from app.storage import db, repository as repo


def _conn():
    db.init_db()
    return db.connect()


def cmd_init(_: argparse.Namespace) -> int:
    db.init_db()
    with db.session() as conn:
        n = pipeline.seed_catalog(conn)
    print(f"Base inicializada. Catálogo: {n} empresas.")
    return 0


def cmd_seed(_: argparse.Namespace) -> int:
    with _conn() as conn:
        n = pipeline.seed_catalog(conn)
    print(f"Catálogo actualizado: {n} empresas.")
    return 0


def cmd_macro(_: argparse.Namespace) -> int:
    with _conn() as conn:
        result = pipeline.ingest_macro(conn)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    with _conn() as conn:
        pipeline.seed_catalog(conn)
        if args.tickers == "all":
            tickers = [c.ticker for c in COMPANIES]
        else:
            tickers = []
            for value in args.tickers.split(","):
                resolved = resolve_ticker(value.strip())
                if not resolved:
                    print(f"Ticker no reconocido: {value}", file=sys.stderr)
                    return 2
                tickers.append(resolved)

        for ticker in tickers:
            print(f"\n=== {ticker} ===", flush=True)
            result = pipeline.ingest_company(
                conn, ticker, prices=not args.no_prices, quarterly=not args.no_quarterly
            )
            for key in ("annual", "quarterly"):
                node = result.get(key)
                if node:
                    print(f"  {key}: {node['periods']} períodos, {len(node['issues'])} validaciones")
                else:
                    print(f"  {key}: sin datos")
            if result.get("prices"):
                print(f"  precios: {result['prices']['records']} registros")
            for err in result.get("errors", []):
                print(f"  ERROR: {err}")
    return 0


def cmd_status(_: argparse.Namespace) -> int:
    with _conn() as conn:
        rows = repo.get_company_rows(conn)
        print(f"{'TICKER':16s} {'PERÍODOS':>8s} {'DESDE':>10s} {'HASTA':>10s}  MONEDA")
        for row in rows:
            coverage = repo.company_coverage(conn, row["ticker"])
            print(
                f"{row['ticker']:16s} {coverage['periods_available']:>8d} "
                f"{str(coverage['first_period'] or '-'):>10s} "
                f"{str(coverage['last_period'] or '-'):>10s}  {row['reporting_currency']}"
            )
        print("\nÚltimas ingestas:")
        for run in repo.recent_ingests(conn, 10):
            print(f"  {run['finished_at']} {run['provider']:16s} {str(run['ticker']):16s} "
                  f"{run['dataset']:22s} {run['status']:8s} {run['records']}")
    return 0


def cmd_import(args: argparse.Namespace) -> int:
    with _conn() as conn:
        result = pipeline.import_manual_file(conn, args.file, args.ticker)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def cmd_quality(args: argparse.Namespace) -> int:
    from app.analytics.quality import quality_report

    with _conn() as conn:
        report = quality_report(conn, resolve_ticker(args.ticker) or args.ticker)
    print(json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cfp", description="Administración de datos")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="Crea la base y siembra el catálogo")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("seed", help="Actualiza el catálogo de empresas")
    p.set_defaults(func=cmd_seed)

    p = sub.add_parser("macro", help="Descarga indicadores macro")
    p.set_defaults(func=cmd_macro)

    p = sub.add_parser("ingest", help="Descarga estados financieros y precios")
    p.add_argument("--tickers", default="all", help="'all' o lista separada por comas")
    p.add_argument("--no-prices", action="store_true")
    p.add_argument("--no-quarterly", action="store_true")
    p.set_defaults(func=cmd_ingest)

    p = sub.add_parser("status", help="Muestra cobertura y últimas ingestas")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("import", help="Importa un CSV manual de estados financieros")
    p.add_argument("--file", required=True)
    p.add_argument("--ticker")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("quality", help="Reporte de calidad de datos")
    p.add_argument("--ticker", required=True)
    p.set_defaults(func=cmd_quality)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

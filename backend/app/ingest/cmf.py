"""Descarga estados anuales desde cmfchile.cl, los compara con la base y, solo si se
pide, importa partidas.

    cd backend
    python -m app.ingest.cmf                                    # descarga y compara
    python -m app.ingest.cmf CENCOSUD.SN --importar interest_expense

No sirve para bancos: la CMF los publica en otro formato.
La página no es una API: si la CMF cambia su diseño, este lector hay que ajustarlo.
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime
from html.parser import HTMLParser

from app.analytics.panel import load_panel
from app.core.config import DB_PATH
from app.domain.catalog import COMPANIES
from app.ingest import pipeline
from app.storage import db

URL = ("https://www.cmfchile.cl/institucional/mercados/entidad.php?mercado=V&rut={rut}"
       "&tipoentidad=RVEMI&vig=VI&control=svs&pestania=3")
RUTS = {
    "ANDINA-B.SN": 91144000, "CCU.SN": 90413000, "CENCOSUD.SN": 93834000,
    "FALABELLA.SN": 90749000, "CMPC.SN": 90222000, "COPEC.SN": 90690000,
    "ENELCHILE.SN": 76536353, "LTM.SN": 89862200, "SQM-B.SN": 93007000,
}
# partida: (estado, sección CMF, etiquetas que se suman)
ITEMS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "revenue": ("IS", "3", ("Ingresos de actividades ordinarias",)),
    "ebit": ("IS", "3", ("Ganancias (pérdidas) de actividades operacionales",)),
    "interest_expense": ("IS", "3", ("Costos financieros",)),
    "income_tax": ("IS", "3", ("Gasto por impuestos a las ganancias",)),
    "net_income_parent": ("IS", "3", (
        "Ganancia (pérdida), atribuible a los propietarios de la controladora",)),
    "cash_and_equivalents": ("BS", "2", ("Efectivo y equivalentes al efectivo",)),
    "total_assets": ("BS", "2", ("Total de activos",)),
    "total_equity": ("BS", "2", ("Patrimonio total",)),
    "equity_parent": ("BS", "2", (
        "Patrimonio atribuible a los propietarios de la controladora",)),
    "total_debt": ("BS", "2", (
        "Otros pasivos financieros corrientes", "Otros pasivos financieros no corrientes",
        "Pasivos por arrendamientos corrientes", "Pasivos por arrendamientos no corrientes")),
    "operating_cash_flow": ("CF", "5", (
        "Flujos de efectivo netos procedentes de (utilizados en) actividades de operación",)),
    "capex": ("CF", "5", (
        "Compras de propiedades, planta y equipo", "Compras de activos intangibles")),
}
POSITIVE = {"capex", "interest_expense"}  # gastos y compras se guardan en positivo
NUMBER = re.compile(r"-?[0-9.]+(,[0-9]+)?|-|")


def _norm(label: str) -> str:
    # La página mezcla codificaciones: comparar solo letras sin tilde evita el problema.
    return re.sub(r"[^a-z]", "", label.encode("ascii", "ignore").decode().lower())


class _Rows(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self.row: list[str] | None = None
        self.cell: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in ("td", "th"):
            if self.row is None:
                self.row = []  # la CMF omite casi todos los <tr> de apertura
            self.cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def parse(html: str, year: int) -> dict[tuple[str, int], tuple[float, str]]:
    """``{(partida, año): (valor en unidades, moneda)}`` del año pedido y el anterior."""
    parser = _Rows()
    parser.feed(html)
    found: dict[tuple[str, str], list[float]] = {}
    currency: dict[str, str] = {}
    section = ""
    for row in parser.rows:
        if row and row[0].startswith("["):
            section = row[0][1]
            money = re.search(r"Moneda: (\w{3}).*\(Miles\)", row[0])
            if money:
                currency[section] = money.group(1)
        elif len(row) == 3 and all(NUMBER.fullmatch(v) for v in row[1:]):
            # Falabella repite bloques (no bancario, banco): vale el primero.
            found.setdefault((section, _norm(row[0])), [
                0.0 if v in ("-", "") else float(v.replace(".", "").replace(",", ".")) * 1000
                for v in row[1:]])
    out = {}
    for item, (_, sec, labels) in ITEMS.items():
        values = [found[(sec, _norm(l))] for l in labels if (sec, _norm(l)) in found]
        if not values or sec not in currency:
            continue
        for column, column_year in enumerate((year, year - 1)):
            total = sum(abs(v[column]) if item in POSITIVE else v[column] for v in values)
            out[(item, column_year)] = (total, currency[sec])
    return out


def download(ticker: str, year: int) -> str:
    body = urllib.parse.urlencode(
        {"mm": "12", "aa": year, "tipo": "C", "tipo_norma": "IFRS"}).encode()
    request = urllib.request.Request(
        URL.format(rut=RUTS[ticker]), data=body, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return response.read().decode("latin-1")


def official_rows(ticker: str, years: list[int]) -> list[dict]:
    """Filas en el formato del importador manual. Descarta otra moneda de reporte."""
    reporting = next(c.reporting_currency for c in COMPANIES if c.ticker == ticker)
    rows: dict[tuple[str, int], dict] = {}
    for filed in sorted(years, reverse=True):  # la presentación más nueva manda
        data = parse(download(ticker, filed), filed)
        if not data:
            print(f"  {ticker} {filed}: la CMF no devolvió estados legibles", file=sys.stderr)
        for (item, year), (value, currency) in data.items():
            if currency != reporting:
                continue
            rows.setdefault((item, year), {
                "ticker": ticker, "period_end": f"{year}-12-31", "fiscal_year": year,
                "fiscal_period": "FY", "statement": ITEMS[item][0], "item": item,
                "value": value, "currency": currency,
                "source": "CMF, estados consolidados IFRS", "source_url": URL.format(rut=RUTS[ticker]),
            })
        time.sleep(1)
    return list(rows.values())


def differences(conn: sqlite3.Connection, rows: list[dict]) -> list[tuple[dict, float | None]]:
    out, panels = [], {}
    for row in rows:
        ticker = row["ticker"]
        if ticker not in panels:
            panels[ticker] = load_panel(conn, ticker, "annual")
        panel = panels[ticker]
        years = [p.fiscal_year for p in panel.periods]
        if row["fiscal_year"] not in years:
            continue
        have = panel.get(row["item"], years.index(row["fiscal_year"]))
        if have is not None and row["item"] in POSITIVE:
            have = abs(have)
        if have is None or abs(have - row["value"]) > max(abs(row["value"]) * 0.005, 1e6):
            out.append((row, have))
    return out


def _write(path, rows: list[dict]) -> None:
    columns = ["ticker", "period_end", "fiscal_year", "fiscal_period", "statement", "item",
               "value", "currency", "source", "source_url"]
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def main(argv: list[str] | None = None) -> None:
    last = date.today().year - 1
    cli = argparse.ArgumentParser(description="Estados anuales desde la CMF")
    cli.add_argument("tickers", nargs="*", help="por defecto, todas las empresas no bancarias")
    cli.add_argument("--anios", nargs="+", type=int, default=[last, last - 2],
                     help="presentaciones a descargar; cada una trae también el año anterior")
    cli.add_argument("--importar", nargs="+", choices=sorted(ITEMS), default=[],
                     help="partidas a importar (respalda la base antes)")
    args = cli.parse_args(argv)
    unknown = set(args.tickers) - set(RUTS)
    if unknown:
        cli.error(f"sin RUT para: {', '.join(sorted(unknown))}")

    rows: list[dict] = []
    for ticker in args.tickers or RUTS:
        print(f"Descargando {ticker}…")
        rows += official_rows(ticker, args.anios)

    folder = DB_PATH.parent.parent / "docs" / "importaciones"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    _write(folder / f"cmf_{stamp}.csv", rows)

    db.init_db()
    with db.session() as conn:
        changed = differences(conn, rows)
    for row, have in changed:
        old = "falta" if have is None else f"{have / 1e6:,.0f}"
        print(f"  {row['ticker']:13} {row['fiscal_year']} {row['item']:22} "
              f"base {old} | CMF {row['value'] / 1e6:,.0f} {row['currency']} (millones)")
    print(f"{len(rows)} datos oficiales, {len(changed)} distintos de la base. "
          f"Guardados en {folder / f'cmf_{stamp}.csv'}")

    chosen = [row for row, _ in changed if row["item"] in args.importar]
    if not args.importar:
        print("No se importó nada. Use --importar <partidas> para cargarlas.")
        return
    if not chosen:
        print("No hay diferencias en las partidas pedidas.")
        return
    backup = DB_PATH.parent / f"platform_antes_cmf_{stamp}.db"
    source, target = sqlite3.connect(DB_PATH), sqlite3.connect(backup)
    source.backup(target)
    source.close()
    target.close()
    path = folder / f"cmf_{stamp}_importado.csv"
    _write(path, chosen)
    with db.session() as conn:
        print(pipeline.import_manual_file(conn, str(path)))
    print(f"Respaldo previo: {backup}")


if __name__ == "__main__":
    main()

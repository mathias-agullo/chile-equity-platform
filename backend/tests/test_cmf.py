from app.ingest.cmf import parse

# Como la CMF: sin <tr> de apertura, en miles y con dos columnas de año.
HTML = """<table><tr><th>[210000] Estado. Moneda: USD - Dólar (Miles)</th><th>a</th><th>b</th></tr>
<td>Otros pasivos financieros corrientes</td><td>1.000</td><td>2.000</td></tr>
<td>Pasivos por arrendamientos corrientes</td><td>500</td><td>-</td></tr></table>
<table><tr><th>[310000] Resultado. Moneda: USD - Dólar (Miles)</th><th>a</th><th>b</th></tr>
<td>Costos financieros</td><td>-30</td><td>40</td></tr>
<td>Ingresos de actividades ordinarias</td><td>9.000</td><td>8.000</td></tr>
<td>Ingresos de actividades ordinarias</td><td>1</td><td>1</td></tr></table>"""


def test_parse_sums_units_and_first_block():
    data = parse(HTML, 2025)
    assert data[("total_debt", 2025)] == (1_500_000, "USD")
    assert data[("total_debt", 2024)] == (2_000_000, "USD")
    assert data[("interest_expense", 2025)] == (30_000, "USD")
    assert data[("revenue", 2025)] == (9_000_000, "USD")

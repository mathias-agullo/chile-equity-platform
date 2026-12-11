import json
import urllib.request

BASE = "http://127.0.0.1:8000/api"

def get(path, method="GET", body=None):
    req = urllib.request.Request(BASE + path, method=method)
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]
    except Exception as e:  # noqa: BLE001
        return None, str(e)

checks = [
    ("/health", "GET", None),
    ("/companies", "GET", None),
    ("/companies/CENCOSUD.SN/summary", "GET", None),
    ("/companies/CENCOSUD.SN/statements?statement=IS&period_type=annual", "GET", None),
    ("/companies/CENCOSUD.SN/ratios", "GET", None),
    ("/companies/CENCOSUD.SN/growth", "GET", None),
    ("/companies/CENCOSUD.SN/market", "GET", None),
    ("/companies/CENCOSUD.SN/valuation/defaults", "GET", None),
    ("/companies/CENCOSUD.SN/valuation/multiples", "GET", None),
    ("/companies/CHILE.SN/valuation/defaults", "GET", None),
    ("/companies/CENCOSUD.SN/comparables", "GET", None),
    ("/macro/summary", "GET", None),
    ("/macro/context/CENCOSUD.SN", "GET", None),
    ("/companies/CENCOSUD.SN/report", "GET", None),
    ("/meta/sources", "GET", None),
    ("/companies/CENCOSUD.SN/valuation/dcf", "POST", {"dcf": {}, "wacc": {}}),
    ("/companies/CENCOSUD.SN/valuation/sensitivity?matrix=all", "POST", {"dcf": {}, "wacc": {}}),
    ("/companies/CENCOSUD.SN/valuation/scenarios", "POST", {"dcf": {}, "wacc": {}}),
]
for path, method, body in checks:
    status, data = get(path, method, body)
    summary = ""
    if isinstance(data, dict):
        keys = list(data)[:8]
        summary = f"keys={keys}"
        if "companies" in data and isinstance(data["companies"], list):
            summary = f"{len(data['companies'])} empresas"
        if "rows" in data and isinstance(data["rows"], list):
            summary = f"{len(data['rows'])} filas"
        if "result" in data and data["result"]:
            summary = f"EV={data['result'].get('enterprise_value')}, VPA={data['result'].get('value_per_share')}, ups={data['result'].get('upside')}"
        if "matrices" in data:
            summary = f"{len(data['matrices'])} matrices"
        if "scenarios" in data:
            summary = f"{[(s['name'], round(s['value_per_share'] or 0, 1)) for s in data['scenarios']]}"
        if "sections" in data:
            summary = f"{len(data['sections'])} secciones"
        if "series" in data and isinstance(data["series"], list):
            summary = f"{len(data['series'])} series"
    elif isinstance(data, list):
        summary = f"lista de {len(data)}"
    print(f"{status} {method:4s} {path:60s} {summary}")

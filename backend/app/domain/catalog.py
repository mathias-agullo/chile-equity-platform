"""Catálogo de empresas chilenas.

Principio: no se inventan identificadores. Cada campo tiene una fuente
declarada. Los RUT se incorporan solo cuando fueron verificados contra el
registro público de la CMF (ver ``docs/FUENTES.md`` y
``backend/scripts/verify_ruts.py``). Si no está verificado, el campo queda en
``None`` con estado ``pending_verification`` y la interfaz lo muestra como
"No disponible".
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class CompanySeed:
    ticker: str
    name: str
    legal_name: str
    sector: str
    industry: str
    industry_group: str
    exchange: str
    reporting_currency: str
    website: str
    is_financial: bool = False
    rut: str | None = None
    rut_source: str | None = None
    rut_verified: bool = False
    description: str = ""
    aliases: tuple[str, ...] = field(default_factory=tuple)
    notes: tuple[str, ...] = field(default_factory=tuple)


# Verificación de RUT: consulta al registro de emisores de la CMF
# (entidad.php?mercado=V&rut=...). Solo se marca ``rut_verified`` cuando el
# nombre devuelto coincide con la razón social.
_CMF = "CMF - Registro de Emisores de Valores"

COMPANIES: tuple[CompanySeed, ...] = (
    CompanySeed(
        ticker="CENCOSUD.SN",
        name="Cencosud",
        legal_name="Cencosud S.A.",
        sector="Consumo discrecional",
        industry="Retail multiformato",
        industry_group="Retail",
        exchange="Bolsa de Santiago",
        reporting_currency="CLP",
        website="https://www.cencosud.com",
        description=(
            "Operador de retail multiformato en Sudamérica: supermercados, "
            "tiendas por departamento, mejoramiento del hogar y centros "
            "comerciales, principalmente en Chile, Argentina, Brasil, Perú y Colombia."
        ),
        aliases=("Cencosud S.A.",),
        notes=(
            "Exposición relevante a Argentina y Brasil: el tipo de cambio y la "
            "inflación de esos mercados afectan márgenes reportados en CLP.",
        ),
    ),
    CompanySeed(
        ticker="FALABELLA.SN",
        name="Falabella",
        legal_name="Falabella S.A.",
        sector="Consumo discrecional",
        industry="Retail y servicios financieros",
        industry_group="Retail",
        exchange="Bolsa de Santiago",
        reporting_currency="CLP",
        website="https://www.falabella.com",
        description=(
            "Conglomerado de retail (tiendas por departamento, mejoramiento del "
            "hogar, supermercados) con un negocio bancario relevante (Banco "
            "Falabella) que aporta una parte significativa del resultado."
        ),
        rut="90.749.000-9",
        rut_source=_CMF,
        rut_verified=True,
        aliases=("Falabella S.A.", "Falabella Retail"),
        notes=(
            "Estructura mixta retail + banca: los ratios de deuda consolidada "
            "incluyen el funding del banco; comparar con retailers puros "
            "distorsiona el análisis.",
        ),
    ),
    CompanySeed(
        ticker="CMPC.SN",
        name="Empresas CMPC",
        legal_name="Empresas CMPC S.A.",
        sector="Materiales",
        industry="Celulosa, papel y productos forestales",
        industry_group="Materiales",
        exchange="Bolsa de Santiago",
        reporting_currency="USD",
        website="https://www.cmpc.com",
        description=(
            "Productor integrado de celulosa, papel, tissue y productos de "
            "embalaje, con operaciones en Chile, Brasil, Argentina, Perú, "
            "México y Colombia. Reporta en dólares estadounidenses."
        ),
        notes=(
            "Ingresos altamente sensibles al precio internacional de la celulosa "
            "y al tipo de cambio CLP/USD.",
        ),
    ),
    CompanySeed(
        ticker="CHILE.SN",
        name="Banco de Chile",
        legal_name="Banco de Chile",
        sector="Financiero",
        industry="Banca comercial",
        industry_group="Bancos",
        exchange="Bolsa de Santiago",
        reporting_currency="CLP",
        website="https://www.bancochile.cl",
        is_financial=True,
        description=(
            "Banco comercial con presencia nacional en banca retail, empresas y "
            "tesorería. Filial del grupo Banco de Chile / SM-Chile."
        ),
        notes=(
            "Institución financiera: el DCF de flujos libres no aplica. Se "
            "requiere DDM o Excess Return Model (ver hoja de ruta).",
        ),
    ),
    CompanySeed(
        ticker="SQM-B.SN",
        name="SQM",
        legal_name="Sociedad Química y Minera de Chile S.A.",
        sector="Materiales",
        industry="Litio y fertilizantes especiales",
        industry_group="Materiales",
        exchange="Bolsa de Santiago",
        reporting_currency="USD",
        website="https://www.sqm.com",
        rut="93.007.000-8",
        rut_source=_CMF,
        rut_verified=True,
        description=(
            "Productor de litio, yodo, potasio y fertilizantes especiales, con "
            "operaciones principalmente en el norte de Chile. Reporta en USD."
        ),
        notes=(
            "Resultados dominados por el precio del litio y por condiciones de "
            "contrato con Corfo (royalties y arriendos).",
        ),
    ),
    CompanySeed(
        ticker="COPEC.SN",
        name="Empresas Copec",
        legal_name="Empresas Copec S.A.",
        sector="Energía",
        industry="Combustibles y productos forestales",
        industry_group="Energía",
        exchange="Bolsa de Santiago",
        reporting_currency="USD",
        website="https://www.empresascopec.cl",
        description=(
            "Holding con exposición a combustibles (Copec, Terpel, Mapco), "
            "forestal (Arauco) y energía. Reporta en USD."
        ),
        notes=(
            "Holding: la valorización por suma de partes es más apropiada que un "
            "DCF consolidado único.",
        ),
    ),
    CompanySeed(
        ticker="LTM.SN",
        name="LATAM Airlines",
        legal_name="LATAM Airlines Group S.A.",
        sector="Industriales",
        industry="Transporte aéreo",
        industry_group="Transporte",
        exchange="Bolsa de Santiago",
        reporting_currency="USD",
        website="https://www.latamairlinesgroup.net",
        rut="89.862.200-2",
        rut_source=_CMF,
        rut_verified=True,
        description=(
            "Principal grupo aerocomercial de Sudamérica, con operaciones de "
            "pasajeros y carga. Reporta en USD."
        ),
        notes=(
            "Estructura de costos fijos y alta sensibilidad al precio del "
            "combustible y al ciclo económico. Salió del proceso de Chapter 11 en 2022.",
        ),
    ),
    CompanySeed(
        ticker="ENELCHILE.SN",
        name="Enel Chile",
        legal_name="Enel Chile S.A.",
        sector="Servicios básicos",
        industry="Generación y distribución eléctrica",
        industry_group="Utilities",
        exchange="Bolsa de Santiago",
        reporting_currency="USD",
        website="https://www.enel.cl",
        description=(
            "Compañía eléctrica integrada con generación (renovable y térmica) y "
            "distribución en Chile. Yahoo Finance reporta sus estados en USD; "
            "verificar contra la memoria anual (la CMF publica en CLP)."
        ),
        notes=(
            "Utility regulada: ingresos y márgenes dependen de tarifas, "
            "hidrología y precio de combustibles.",
        ),
    ),
    CompanySeed(
        ticker="CCU.SN",
        name="CCU",
        legal_name="Compañía Cervecerías Unidas S.A.",
        sector="Consumo básico",
        industry="Bebidas",
        industry_group="Bebidas",
        exchange="Bolsa de Santiago",
        reporting_currency="CLP",
        website="https://www.ccu.cl",
        description=(
            "Productor y distribuidor de cerveza, bebidas gaseosas, aguas y "
            "vinos en Chile, Argentina, Bolivia, Paraguay y Uruguay."
        ),
        notes=("Exposición a Argentina: tipo de cambio y control de precios.",),
    ),
    CompanySeed(
        ticker="ANDINA-B.SN",
        name="Coca-Cola Andina",
        legal_name="Embotelladora Andina S.A.",
        sector="Consumo básico",
        industry="Bebidas no alcohólicas",
        industry_group="Bebidas",
        exchange="Bolsa de Santiago",
        reporting_currency="CLP",
        website="https://www.coca-cola-andina.com",
        rut="91.144.000-8",
        rut_source=_CMF,
        rut_verified=True,
        description=(
            "Embotellador de Coca-Cola para Chile, Brasil, Argentina y Paraguay. "
            "Opera con licencias territoriales del sistema Coca-Cola."
        ),
        notes=("Volúmenes ligados al consumo interno y al turismo.",),
    ),
)

BY_TICKER: dict[str, CompanySeed] = {c.ticker: c for c in COMPANIES}


def resolve_ticker(value: str) -> str | None:
    """Acepta ticker completo, alias o nombre corto y devuelve el ticker."""
    raw = value.strip().upper()
    if raw in BY_TICKER:
        return raw
    for c in COMPANIES:
        if raw in {c.ticker.upper(), c.ticker.replace(".SN", "").upper(), c.name.upper(),
                   c.legal_name.upper()}:
            return c.ticker
    for c in COMPANIES:
        if raw and (raw in c.name.upper() or raw in c.legal_name.upper()):
            return c.ticker
    return None


def peers_for(ticker: str) -> list[str]:
    """Comparables por grupo industrial (excluye la propia empresa)."""
    seed = BY_TICKER.get(ticker)
    if not seed:
        return []
    return [
        c.ticker for c in COMPANIES
        if c.industry_group == seed.industry_group and c.ticker != ticker
    ]

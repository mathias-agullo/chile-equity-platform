"""Catálogo canónico de partidas financieras.

Cada partida tiene un identificador estable, una etiqueta en español, el estado
al que pertenece y una lista ordenada de alias observados en los proveedores.
El normalizador usa el primer alias con dato no nulo, de modo que el mapeo se
mantiene explícito y auditable.

Regla del proyecto: una partida ausente se guarda como ``None``; nunca se
reemplaza por cero.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ItemDef:
    key: str
    label: str
    statement: str
    unit: str = "currency"  # currency | shares | per_share | percent
    aliases: tuple[str, ...] = field(default_factory=tuple)
    derived: str | None = None
    note: str | None = None


# ---------------------------------------------------------------------------
# Estado de resultados (IS)
# ---------------------------------------------------------------------------
INCOME_ITEMS: tuple[ItemDef, ...] = (
    ItemDef(
        "revenue",
        "Ingresos operacionales",
        "IS",
        aliases=("Operating Revenue", "Total Revenue", "Revenue"),
        note="Para bancos corresponde a ingresos operacionales totales "
        "(intereses + comisiones), no a margen financiero neto.",
    ),
    ItemDef(
        "cost_of_revenue",
        "Costo de ventas",
        "IS",
        aliases=("Cost Of Revenue", "Reconciled Cost Of Revenue"),
    ),
    ItemDef(
        "gross_profit",
        "Utilidad bruta",
        "IS",
        aliases=("Gross Profit",),
        derived="revenue - cost_of_revenue",
    ),
    ItemDef(
        "sga",
        "Gastos de administración y ventas",
        "IS",
        aliases=("Selling General And Administration",),
    ),
    ItemDef(
        "operating_expense",
        "Gastos operacionales totales",
        "IS",
        aliases=("Operating Expense", "Total Expenses"),
    ),
    ItemDef(
        "ebit",
        "EBIT",
        "IS",
        aliases=("EBIT", "Operating Income"),
        note="Se toma el EBIT reportado por el proveedor; si no existe, se "
        "deriva de utilidad bruta menos gastos operacionales.",
    ),
    ItemDef(
        "ebitda_reported",
        "EBITDA reportado",
        "IS",
        aliases=("EBITDA", "Normalized EBITDA"),
        note="Valor tal como lo entrega el proveedor. Se conserva para comparación, "
        "pero no se usa como base de cálculo si difiere de EBIT + D&A.",
    ),
    ItemDef(
        "ebitda",
        "EBITDA (EBIT + D&A)",
        "IS",
        derived="ebit + depreciation_amortization",
        note="Medida canónica y verificable. Si no hay D&A en el estado de resultados, "
        "se usa la del estado de flujo. Si no existe ninguna, queda no disponible.",
    ),
    ItemDef(
        "depreciation_amortization",
        "Depreciación y amortización",
        "IS",
        aliases=(
            "Depreciation And Amortization In Income Statement",
            "Depreciation Income Statement",
            "Depreciation Amortization Depletion Income Statement",
            "Reconciled Depreciation",
        ),
    ),
    ItemDef(
        "net_interest_income",
        "Margen financiero neto",
        "IS",
        aliases=("Net Interest Income",),
        note="Solo tiene interpretación de margen para instituciones financieras.",
    ),
    ItemDef(
        "interest_expense",
        "Gastos financieros",
        "IS",
        aliases=("Interest Expense", "Interest Expense Non Operating"),
    ),
    ItemDef(
        "interest_income",
        "Ingresos financieros",
        "IS",
        aliases=("Interest Income", "Interest Income Non Operating"),
    ),
    ItemDef(
        "pretax_income",
        "Utilidad antes de impuestos",
        "IS",
        aliases=("Pretax Income",),
    ),
    ItemDef(
        "income_tax",
        "Impuesto a la renta",
        "IS",
        aliases=("Tax Provision",),
        note="Signo según reporte: positivo = gasto tributario.",
    ),
    ItemDef(
        "net_income",
        "Utilidad neta",
        "IS",
        aliases=("Net Income",),
    ),
    ItemDef(
        "net_income_parent",
        "Utilidad neta atribuible a controladores",
        "IS",
        aliases=("Net Income Common Stockholders", "Diluted NI Availto Com Stockholders"),
    ),
    ItemDef(
        "minority_interest_is",
        "Participación no controladora (resultado)",
        "IS",
        aliases=("Minority Interests",),
    ),
    ItemDef(
        "eps_diluted",
        "Utilidad por acción diluida",
        "IS",
        unit="per_share",
        aliases=("Diluted EPS", "Basic EPS"),
    ),
    ItemDef(
        "shares_diluted",
        "Acciones diluidas promedio",
        "IS",
        unit="shares",
        aliases=("Diluted Average Shares", "Basic Average Shares"),
    ),
)

# ---------------------------------------------------------------------------
# Balance general (BS)
# ---------------------------------------------------------------------------
BALANCE_ITEMS: tuple[ItemDef, ...] = (
    ItemDef("cash_and_equivalents", "Caja y equivalentes", "BS",
            aliases=("Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments")),
    ItemDef("short_term_investments", "Inversiones financieras corrientes", "BS",
            aliases=("Other Short Term Investments",)),
    ItemDef("accounts_receivable", "Cuentas por cobrar", "BS",
            aliases=("Accounts Receivable", "Receivables")),
    ItemDef("inventory", "Inventarios", "BS", aliases=("Inventory",)),
    ItemDef("current_assets", "Activos corrientes", "BS", aliases=("Current Assets",)),
    ItemDef("ppe_net", "Propiedades, planta y equipo (neto)", "BS", aliases=("Net PPE",)),
    ItemDef("goodwill", "Goodwill", "BS", aliases=("Goodwill",)),
    ItemDef("intangible_assets", "Activos intangibles", "BS",
            aliases=("Other Intangible Assets", "Goodwill And Other Intangible Assets")),
    ItemDef("long_term_investments", "Inversiones de largo plazo", "BS",
            aliases=("Long Term Equity Investment", "Investmentsin Associatesat Cost",
                     "Investmentin Financial Assets")),
    ItemDef("non_current_assets", "Activos no corrientes", "BS",
            aliases=("Total Non Current Assets",)),
    ItemDef("total_assets", "Total activos", "BS", aliases=("Total Assets",)),
    ItemDef("accounts_payable", "Cuentas por pagar", "BS",
            aliases=("Accounts Payable", "Payables", "Payables And Accrued Expenses")),
    ItemDef("short_term_debt", "Deuda financiera corriente", "BS",
            aliases=("Current Debt", "Current Debt And Capital Lease Obligation")),
    ItemDef("current_liabilities", "Pasivos corrientes", "BS", aliases=("Current Liabilities",)),
    ItemDef("long_term_debt", "Deuda financiera no corriente", "BS",
            aliases=("Long Term Debt", "Long Term Debt And Capital Lease Obligation")),
    ItemDef("non_current_liabilities", "Pasivos no corrientes", "BS",
            aliases=("Total Non Current Liabilities Net Minority Interest",)),
    ItemDef("total_liabilities", "Total pasivos", "BS",
            aliases=("Total Liabilities Net Minority Interest",),
            derived="total_assets - total_equity"),
    ItemDef("equity_parent", "Patrimonio atribuible a controladores", "BS",
            aliases=("Stockholders Equity", "Common Stock Equity")),
    ItemDef("minority_interest_bs", "Participación no controladora (patrimonio)", "BS",
            aliases=("Minority Interest",)),
    ItemDef("total_equity", "Patrimonio total", "BS",
            aliases=("Total Equity Gross Minority Interest",),
            derived="equity_parent + minority_interest_bs"),
    ItemDef("lease_liabilities", "Pasivos por arrendamientos (incluidos en la deuda)", "BS"),
    ItemDef("total_debt", "Deuda financiera total", "BS",
            derived="short_term_debt + long_term_debt"),
    ItemDef("net_debt", "Deuda financiera neta", "BS",
            derived="total_debt - cash_and_equivalents - short_term_investments"),
)

# ---------------------------------------------------------------------------
# Estado de flujo de efectivo (CF)
# ---------------------------------------------------------------------------
CASHFLOW_ITEMS: tuple[ItemDef, ...] = (
    ItemDef("operating_cash_flow", "Flujo operacional", "CF",
            aliases=("Operating Cash Flow", "Cash Flowsfromusedin Operating Activities Direct")),
    ItemDef("capex", "Inversiones de capital (CAPEX)", "CF",
            aliases=("Capital Expenditure", "Purchase Of PPE", "Net PPE Purchase And Sale"),
            note="Se normaliza en valor absoluto: representa desembolso."),
    ItemDef("interest_paid_operating", "Intereses pagados dentro del flujo operacional", "CF",
            note="0 si la empresa los registra en financiamiento."),
    ItemDef("other_lt_asset_purchases", "Compras de otros activos a largo plazo", "CF"),
    ItemDef("lease_payments", "Pagos de pasivos por arrendamientos", "CF"),
    ItemDef("lease_interest", "Interés pagado por arrendamientos", "CF"),
    ItemDef("investing_cash_flow", "Flujo de inversión", "CF", aliases=("Investing Cash Flow",)),
    ItemDef("financing_cash_flow", "Flujo de financiamiento", "CF", aliases=("Financing Cash Flow",)),
    ItemDef("depreciation_cf", "Depreciación y amortización (flujo)", "CF",
            aliases=("Depreciation And Amortization", "Depreciation Amortization Depletion")),
    ItemDef("dividends_paid", "Dividendos pagados", "CF",
            aliases=("Cash Dividends Paid", "Common Stock Dividend Paid"),
            note="Se normaliza en valor absoluto."),
    ItemDef("change_in_working_capital", "Variación de capital de trabajo", "CF",
            aliases=("Change In Working Capital",)),
    ItemDef("free_cash_flow", "Flujo de caja libre", "CF",
            derived="operating_cash_flow - capex"),
    ItemDef("net_change_in_cash", "Variación neta de efectivo", "CF",
            aliases=("Changes In Cash", "Net Change In Cash")),
)

ALL_ITEMS: tuple[ItemDef, ...] = INCOME_ITEMS + BALANCE_ITEMS + CASHFLOW_ITEMS

ITEMS_BY_KEY: dict[str, ItemDef] = {i.key: i for i in ALL_ITEMS}

ITEMS_BY_STATEMENT: dict[str, tuple[ItemDef, ...]] = {
    "IS": INCOME_ITEMS,
    "BS": BALANCE_ITEMS,
    "CF": CASHFLOW_ITEMS,
}

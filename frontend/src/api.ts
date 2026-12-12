/** Cliente tipado de la API. Todas las cifras provienen del backend;
 *  el frontend no calcula ni completa datos. */

export type AssumptionKind =
  | "observed"
  | "computed"
  | "assumption_default"
  | "manual_assumption"
  | "user_input";

export type MetricStatus = "ok" | "undefined" | "insufficient_data" | "not_applicable";

export interface Assumption {
  value: number | null;
  unit: string;
  kind: AssumptionKind;
  source: string | null;
  as_of: string | null;
  rationale: string | null;
}

export interface Company {
  ticker: string;
  name: string;
  legal_name: string;
  rut: string | null;
  rut_verified: boolean;
  rut_source: string | null;
  sector: string;
  industry: string;
  industry_group: string;
  exchange: string;
  reporting_currency: string;
  website: string;
  is_financial: boolean;
  description: string;
  notes: string[];
  periods_available: number;
  first_period: string | null;
  last_period: string | null;
  last_ingest: string | null;
  data_status: string;
}

export interface ValidationIssue {
  code: string;
  level: "error" | "warning" | "info";
  message: string;
  ticker?: string | null;
  fiscal_year?: number | null;
  fiscal_period?: string | null;
  field?: string | null;
  expected?: number | null;
  observed?: number | null;
}

export interface DataQualityReport {
  ticker: string;
  checked_at: string;
  periods_checked: number;
  issues: ValidationIssue[];
  score: number | null;
  summary: Record<string, number>;
}

export interface MarketSnapshot {
  ticker: string;
  as_of: string | null;
  price: number | null;
  currency: string | null;
  market_cap: number | null;
  shares_outstanding: number | null;
  week52_high: number | null;
  week52_low: number | null;
  volume_avg_30d: number | null;
  beta: number | null;
  beta_benchmark: string | null;
  beta_note: string | null;
  market_cap_note: string | null;
  beta_r_squared: number | null;
  beta_observations: number | null;
  beta_start: string | null;
  beta_end: string | null;
  beta_frequency: string | null;
  dividend_yield: number | null;
  source: string | null;
  source_url: string | null;
  retrieved_at: string | null;
  stale_days: number | null;
}

export interface CompanySummary {
  company: Company;
  latest_period: {
    fiscal_year: number;
    end_date: string;
    currency: string | null;
    revenue: number | null;
    ebitda: number | null;
    ebit: number | null;
    net_income: number | null;
    total_assets: number | null;
    net_debt: number | null;
    equity: number | null;
    net_debt_includes_leases?: boolean;
  } | null;
  market: MarketSnapshot | null;
  quality: DataQualityReport;
  freshness: {
    statements_last_update: string | null;
    statements_age_days: number | null;
    statements_source: string | null;
    prices_last_update: string | null;
    prices_age_days: number | null;
  };
  generated_at: string;
}

export interface StatementColumn {
  period_id: number;
  label: string;
  fiscal_year: number;
  fiscal_period: string;
  end_date: string;
  currency: string | null;
}

export interface StatementRow {
  item: string;
  label: string;
  unit: string;
  values: Record<string, number | null>;
  is_derived: boolean;
  formula: string | null;
  source_labels: Record<string, string | null>;
}

export interface StatementTable {
  ticker: string;
  statement: string;
  period_type: string;
  currency: string | null;
  columns: StatementColumn[];
  rows: StatementRow[];
  notes: string[];
}

export interface MetricOut {
  key: string;
  label: string;
  category: string;
  unit: string;
  formula: string;
  value: number | null;
  status: MetricStatus;
  reason: string | null;
  applicability: string;
  inputs: Record<string, number | null>;
  fiscal_year: number | null;
  fiscal_period: string | null;
  end_date: string | null;
  quality: "high" | "medium" | "low";
  quality_notes: string[];
}

export interface RatioSeries {
  key: string;
  label: string;
  category: string;
  unit: string;
  formula: string;
  applicability: string;
  description: string | null;
  values: MetricOut[];
}

export interface GrowthBlock {
  fiscal_year: number;
  revenue_growth: number | null;
  ebitda_growth: number | null;
  net_income_growth: number | null;
}

export interface CagrBlock {
  metric: string;
  years: number;
  start_year: number | null;
  end_year: number | null;
  start_value: number | null;
  end_value: number | null;
  cagr: number | null;
  status: MetricStatus;
  reason: string | null;
}

export interface ReturnStats {
  window: string;
  days: number;
  total_return: number | null;
  annualized_return: number | null;
  annualized_volatility: number | null;
  max_drawdown: number | null;
  sharpe: number | null;
  observations: number;
}

export interface MultipleOut {
  key: string;
  label: string;
  value: number | null;
  basis: string;
  inputs: Record<string, number | null>;
  status: MetricStatus;
  reason: string | null;
}

export interface MarketPageData {
  ticker: string;
  available: boolean;
  reason?: string;
  snapshot?: MarketSnapshot;
  returns?: ReturnStats[];
  beta?: { beta: number | null; observations: number; r2: number | null; note: string } | null;
  benchmark?: { name: string; is_official: boolean; note: string };
  multiples?: MultipleOut[];
  multiple_inputs?: Record<string, unknown>;
  notes?: string[];
  risk_free?: number | null;
}

export interface PricePoint {
  date: string;
  close: number | null;
  adj_close: number | null;
  volume: number | null;
}

export interface DcfInputs {
  currency: string;
  base_year: number;
  base_revenue: number;
  projection_years: number;
  revenue_growth: number[];
  ebitda_margin: number[];
  da_pct_revenue: number[];
  capex_pct_revenue: number[];
  nwc_pct_revenue: number[];
  tax_rate: number;
  wacc: number;
  terminal_growth: number;
  terminal_method: string;
  exit_ev_ebitda: number | null;
  net_debt: number;
  minority_interest: number;
  associates: number;
  shares_outstanding: number | null;
  assumptions: Record<string, Assumption>;
}

export interface ProjectionRow {
  year: number;
  revenue: number | null;
  growth: number | null;
  ebitda: number | null;
  ebitda_margin: number | null;
  depreciation_amortization: number | null;
  ebit: number | null;
  taxes: number | null;
  nopat: number | null;
  capex: number | null;
  nwc: number | null;
  delta_nwc: number | null;
  fcff: number | null;
  discount_factor: number | null;
  pv_fcff: number | null;
  formulas: Record<string, string>;
}

export interface TerminalValue {
  method: string;
  fcff_terminal: number | null;
  growth: number | null;
  wacc: number | null;
  value: number | null;
  present_value: number | null;
  implied_exit_multiple: number | null;
}

export interface DCFCheck {
  code: string;
  level: string;
  message: string;
}

export interface DCFResult {
  low: number | null;
  high: number | null;
  level: string;
  ticker: string | null;
  currency: string;
  base_year: number;
  projection_years: number;
  projections: ProjectionRow[];
  terminal: TerminalValue;
  pv_explicit: number | null;
  enterprise_value: number | null;
  net_debt: number | null;
  minority_interest: number | null;
  associates: number | null;
  equity_value: number | null;
  shares_outstanding: number | null;
  value_per_share: number | null;
  current_price: number | null;
  upside: number | null;
  terminal_value_share_of_ev: number | null;
  implied_ev_ebitda: number | null;
  checks: DCFCheck[];
  assumptions: Record<string, Assumption>;
  methodology: string;
}

export interface WaccOut {
  cost_of_equity: number | null;
  after_tax_cost_of_debt: number | null;
  wacc: number | null;
  components: Record<string, number | null>;
  warnings: string[];
}

export interface DefaultsResponse {
  ticker: string;
  supported: boolean;
  reason: string | null;
  currency: string | null;
  assumptions: Record<string, Assumption>;
  wacc_parameters: Record<string, Assumption>;
  wacc: WaccOut | null;
  current_price: number | null;
  warnings: string[];
}

export interface DcfResponse {
  ticker: string;
  supported: boolean;
  reason: string | null;
  short_reason: string | null;
  result: DCFResult | null;
  wacc: WaccOut | null;
  warnings: string[];
}

export interface BankResult {
  ticker: string;
  supported: boolean;
  reason: string | null;
  currency: string | null;
  fiscal_year: number | null;
  book_value_per_share: number | null;
  roe: number | null;
  roe_by_year: Record<string, number>;
  cost_of_equity: number | null;
  risk_free: number | null;
  beta: number | null;
  erp: number | null;
  growth: number | null;
  value_per_share: number | null;
  low: number | null;
  high: number | null;
  current_price: number | null;
  upside: number | null;
  notes: string[];
}

export interface SensitivityMatrix {
  row_param: string;
  col_param: string;
  row_label: string;
  col_label: string;
  row_values: number[];
  col_values: number[];
  metric: string;
  values: (number | null)[][];
  base_cell: [number, number] | null;
}

export interface ScenarioResult {
  name: string;
  description: string;
  value_per_share: number | null;
  enterprise_value: number | null;
  equity_value: number | null;
  wacc: number | null;
  terminal_growth: number | null;
  revenue_growth: number | null;
  ebitda_margin: number | null;
  upside: number | null;
}

export interface ScenarioSet {
  scenarios: ScenarioResult[];
  current_price: number | null;
  currency: string;
}

export interface ComparableRow {
  ticker: string;
  name: string;
  industry: string;
  industry_group: string;
  currency: string | null;
  is_financial: boolean;
  fiscal_year: number | null;
  revenue: number | null;
  revenue_growth: number | null;
  ebitda_margin: number | null;
  net_margin: number | null;
  roe: number | null;
  roa: number | null;
  net_debt_ebitda: number | null;
  liabilities_assets: number | null;
  pe: number | null;
  pb: number | null;
  ev_ebitda: number | null;
  ev_ebit: number | null;
  market_cap: number | null;
  unavailable: string[];
}

export interface ComparablesResponse {
  base: string;
  peers: string[];
  rows: ComparableRow[];
  notes: string[];
}

export interface MacroItem {
  code: string;
  label: string;
  unit: string;
  official: boolean;
  value: number | null;
  date: string | null;
  source: string | null;
  age_days?: number | null;
  stale: boolean;
  status: string;
}

export interface MacroSummary {
  generated_at: string;
  series: MacroItem[];
  source_note: string;
}

export interface MacroSeries {
  code: string;
  label: string;
  unit: string;
  official: boolean;
  available: boolean;
  points: { date: string; value: number }[];
  source?: string;
}

export interface MacroContext {
  ticker: string;
  industry_group: string;
  caveat: string;
  indicators: {
    code: string;
    label: string;
    unit: string;
    value: number | null;
    date: string | null;
    channel: string;
    note: string;
  }[];
}

export interface ReportBlock {
  kind: string;
  text: string | null;
  items: string[];
  table: { columns: string[]; rows: (string | number)[][] } | null;
  evidence: string[];
}

export interface ReportSection {
  id: string;
  title: string;
  blocks: ReportBlock[];
}

export interface Report {
  ticker: string;
  company_name: string;
  generated_at: string;
  currency: string | null;
  disclaimer: string;
  sections: ReportSection[];
  sources: { name: string; role: string; url: string }[];
}

export interface SourceInfo {
  generated_at: string;
  providers: {
    name: string;
    kind: string;
    available: boolean;
    note: string;
    url: string | null;
  }[];
  hierarchy: string[];
}

const BASE = "/api";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}) },
    ...init,
  });
  if (!response.ok) {
    let detail = `Error ${response.status}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail)) detail = body.detail.map((d: { msg: string }) => d.msg).join("; ");
    } catch {
      /* respuesta sin JSON */
    }
    throw new ApiError(detail, response.status);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Record<string, unknown>>("/health"),
  companies: () => request<Company[]>("/companies"),
  company: (ticker: string) => request<Company>(`/companies/${ticker}`),
  summary: (ticker: string) => request<CompanySummary>(`/companies/${ticker}/summary`),
  statements: (ticker: string, statement: string, periodType: string) =>
    request<StatementTable>(
      `/companies/${ticker}/statements?statement=${statement}&period_type=${periodType}`,
    ),
  periods: (ticker: string, periodType: string) =>
    request<Record<string, unknown>[]>(`/companies/${ticker}/periods?period_type=${periodType}`),
  ratios: (ticker: string) => request<RatioSeries[]>(`/companies/${ticker}/ratios`),
  ratioCatalog: () => request<Record<string, unknown>[]>("/ratios/catalog"),
  growth: (ticker: string) =>
    request<{ yearly: GrowthBlock[]; cagr: CagrBlock[] }>(`/companies/${ticker}/growth`),
  market: (ticker: string) =>
    request<MarketPageData>(`/companies/${ticker}/market`),
  prices: (ticker: string, limit = 3000) =>
    request<{ ticker: string; available: boolean; points: PricePoint[] }>(
      `/companies/${ticker}/prices?limit=${limit}`,
    ),
  benchmark: () =>
    request<{
      available: boolean;
      name?: string;
      is_official?: boolean;
      points: { date: string; level: number }[];
    }>("/market/benchmark"),
  valuationDefaults: (ticker: string) =>
    request<DefaultsResponse>(`/companies/${ticker}/valuation/defaults`),
  bankValuation: (ticker: string) => request<BankResult>(`/companies/${ticker}/valuation/bank`),
  runDcf: (ticker: string, dcf: Record<string, number | string | null>, wacc: Record<string, number | null>, save = false) =>
    request<DcfResponse>(`/companies/${ticker}/valuation/dcf`, {
      method: "POST",
      body: JSON.stringify({ dcf, wacc, save }),
    }),
  sensitivity: (ticker: string, dcf: Record<string, number | string | null>, wacc: Record<string, number | null>, matrix = "all") =>
    request<{ ticker: string; supported: boolean; reason?: string; matrices: SensitivityMatrix[] }>(
      `/companies/${ticker}/valuation/sensitivity?matrix=${matrix}`,
      { method: "POST", body: JSON.stringify({ dcf, wacc, save: false }) },
    ),
  scenarios: (ticker: string, dcf: Record<string, number | string | null>, wacc: Record<string, number | null>) =>
    request<ScenarioSet>(`/companies/${ticker}/valuation/scenarios`, {
      method: "POST",
      body: JSON.stringify({ dcf, wacc, save: false }),
    }),
  multiples: (ticker: string) =>
    request<{
      ticker: string;
      multiples: MultipleOut[];
      inputs: Record<string, unknown>;
      notes: string[];
      methodology: string;
    }>(`/companies/${ticker}/valuation/multiples`),
  comparables: (ticker: string, peers?: string[]) =>
    request<ComparablesResponse>(
      `/companies/${ticker}/comparables${peers?.length ? `?peers=${peers.join(",")}` : ""}`,
    ),
  macroSummary: () => request<MacroSummary>("/macro/summary"),
  macroSeries: (code: string) => request<MacroSeries>(`/macro/series/${code}`),
  macroContext: (ticker: string) => request<MacroContext>(`/macro/context/${ticker}`),
  report: (ticker: string) => request<Report>(`/companies/${ticker}/report`),
  sources: () => request<SourceInfo>("/meta/sources"),
  datasets: () => request<Record<string, unknown>[]>("/meta/datasets"),
  methodology: () => request<Record<string, string>>("/meta/methodology"),
};

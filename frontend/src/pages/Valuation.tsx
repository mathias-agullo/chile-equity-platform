import { useEffect, useState } from "react";
import { api, type DefaultsResponse, type DCFResult, type SensitivityMatrix, type ScenarioSet } from "../api";
import {
  Badge,
  Callout,
  Card,
  CardBody,
  CardHead,
  DataTable,
  ErrorBox,
  Loading,
  PageHeader,
  SectionTitle,
  Stat,
} from "../components/ui";
import { useCompany } from "../company";
import { fmtMoney, fmtNumber, fmtFractionPct as fmtPct, fmtRange, fmtUpsideRange } from "../format";

import BankValuation from "./BankValuation";

export default function Valuation() {
  const { ticker, company } = useCompany();
  const [defaults, setDefaults] = useState<DefaultsResponse | null>(null);
  const [result, setResult] = useState<DCFResult | null>(null);
  const [warnings, setWarnings] = useState<string[]>([]);
  const [sensitivity, setSensitivity] = useState<SensitivityMatrix[]>([]);
  const [scenarios, setScenarios] = useState<ScenarioSet | null>(null);
  const [loading, setLoading] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Form inputs for overrides
  const [overrides, setOverrides] = useState<Record<string, string>>({});
  const [waccOverrides, setWaccOverrides] = useState<Record<string, string>>({});

  const loadValuation = (tk: string) => {
    setLoading(true);
    setError(null);
    api
      .valuationDefaults(tk)
      .then((def) => {
        setDefaults(def);
        if (def.supported) {
          const init: Record<string, string> = {};
          for (const [k, v] of Object.entries(def.assumptions)) {
            if (v.value !== null && v.value !== undefined) {
              init[k] = String(v.value);
            }
          }
          setOverrides(init);
          const wInit: Record<string, string> = {};
          for (const [k, v] of Object.entries(def.wacc_parameters)) {
            if (v.value !== null && v.value !== undefined) {
              wInit[k] = String(v.value);
            }
          }
          setWaccOverrides(wInit);

          return api.runDcf(tk, {}, {}).then((res) => {
            setResult(res.result);
            setWarnings(res.warnings);
            return Promise.all([
              api.sensitivity(tk, {}, {}).catch(() => ({ matrices: [] })),
              api.scenarios(tk, {}, {}).catch(() => null),
            ]);
          });
        }
      })
      .then((extra) => {
        if (extra) {
          setSensitivity(extra[0].matrices ?? []);
          setScenarios(extra[1]);
        }
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Error en valorización"))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (!ticker) return;
    loadValuation(ticker);
  }, [ticker]);

  const handleRun = (e: React.FormEvent) => {
    e.preventDefault();
    if (!ticker) return;
    setCalculating(true);
    setError(null);

    // Solo lo que el usuario cambió: reenviar los defectos los marcaría como suyos
    // y el WACC por defecto anularía la edición de sus componentes.
    const changed = (values: Record<string, string>, base: DefaultsResponse["assumptions"] = {}) =>
      Object.fromEntries(
        Object.entries(values)
          .filter(([k, v]) => v !== "" && Number(v) !== base[k]?.value)
          .map(([k, v]) => [k, Number(v)]),
      );
    const dcfPayload: Record<string, number> = changed(overrides, defaults?.assumptions);
    const waccPayload: Record<string, number> = changed(waccOverrides, defaults?.wacc_parameters);

    api
      .runDcf(ticker, dcfPayload, waccPayload)
      .then((res) => {
        if (!res.supported) {
          setError(res.reason ?? "Valorización no soportada.");
        } else {
          setResult(res.result ?? null);
          setWarnings(res.warnings);
        }
        return Promise.all([
          api.sensitivity(ticker, dcfPayload, waccPayload).catch(() => ({ matrices: [] })),
          api.scenarios(ticker, dcfPayload, waccPayload).catch(() => null),
        ]);
      })
      .then((extra) => {
        if (extra) {
          setSensitivity(extra[0].matrices ?? []);
          setScenarios(extra[1]);
        }
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Error al recalcular"))
      .finally(() => setCalculating(false));
  };

  if (!ticker) return <div className="empty">Seleccione una empresa en la barra superior.</div>;
  if (loading) return <Loading label="Cargando modelo de valorización…" />;

  if (company?.is_financial) return <BankValuation ticker={ticker} name={company.name} />;

  if (defaults && !defaults.supported) {
    return (
      <>
        <PageHeader kicker="Valorización" title={company?.name ?? ticker} lede="Modelo de descuento de flujos (DCF)" />
        <Callout tone="error">
          <strong>Valorización no disponible.</strong> {defaults.reason}
        </Callout>
      </>
    );
  }

  return (
    <>
      <PageHeader
        kicker="Valorización"
        title={company?.name ?? ticker}
        lede="Flujo de caja libre para la firma (FCFF), WACC basado en CAPM y estructura de capital, matrices de sensibilidad y escenarios. Cada supuesto declara su origen y es editable."
      />

      {error && <ErrorBox message={error} />}

      {result?.checks.some((c) => c.code === "review_note") && (
        <Callout tone="warning">
          <strong>
            {result.level === "no_concluyente"
              ? "No concluyente: no usar una cifra única."
              : result.level === "sin_valorizacion" ? "Sin valorización." : "Orientativa."}
          </strong>
          {result.checks.filter((c) => c.code === "review_note").map((c) => (
            <div key={c.message}>{c.message}</div>
          ))}
        </Callout>
      )}

      {warnings.length > 0 && (
        <Callout tone="warning">
          <strong>Advertencias de la valorización</strong>
          {warnings.map((w, idx) => (
            <div key={idx}>{w}</div>
          ))}
        </Callout>
      )}

      {result && (
        <div className="grid cols-4" style={{ marginBottom: 20 }}>
          <Card>
            <Stat
              label={result.level === "no_concluyente" ? "Rango de valor por acción" : "Valor por acción"}
              value={
                result.level === "no_concluyente"
                  ? fmtRange(result.low, result.high, result.currency)
                  : result.value_per_share !== null
                    ? `${fmtMoney(result.value_per_share, result.currency)}`
                    : "Sin valorización"
              }
              sub={
                (result.current_price ? `Precio actual: ${fmtMoney(result.current_price, result.currency)}` : "") +
                (result.level === "no_concluyente" ? "" : ` · rango ${fmtRange(result.low, result.high, result.currency)}`)
              }
              tone="accent"
              small
            />
          </Card>
          <Card>
            <Stat
              label="Upside / Downside"
              value={
                result.level === "no_concluyente"
                  ? fmtUpsideRange(result.low, result.high, result.current_price)
                  : result.upside !== null ? fmtPct(result.upside) : "—"
              }
              sub={
                result.level === "no_concluyente" || result.upside === null
                  ? undefined
                  : result.upside >= 0 ? "Potencial alcista" : "Sobre valor de mercado"
              }
              tone={
                result.level === "no_concluyente" || result.upside === null
                  ? undefined
                  : result.upside >= 0 ? "positive" : "negative"
              }
              small
            />
          </Card>
          <Card>
            <Stat
              label="Enterprise Value"
              value={fmtMoney(result.enterprise_value, result.currency, { compact: true })}
              small
              title={fmtMoney(result.enterprise_value, result.currency)}
            />
          </Card>
          <Card>
            <Stat
              label="WACC"
              value={result.terminal.wacc !== null ? fmtPct(result.terminal.wacc) : "—"}
              sub="Costo promedio de capital"
              small
            />
          </Card>
        </div>
      )}

      <div className="section grid cols-2">
        <Card>
          <CardHead title="Parámetros del WACC y CAPM" aside={<Badge tone="info">editable</Badge>} />
          <CardBody>
            <form onSubmit={handleRun}>
              <p className="note tiny">Tasas y ponderaciones en fracción: 0,08 = 8%.</p>
              <div className="stack" style={{ gap: 12 }}>
                {Object.entries(defaults?.wacc_parameters ?? {}).map(([key, assumption]) => (
                  <div key={key} className="row between" style={{ alignItems: "center", gap: 10 }}>
                    <div style={{ flex: 1 }}>
                      <label htmlFor={`w-${key}`} style={{ fontSize: 12, fontWeight: 600, display: "block" }}>
                        {key.replace(/_/g, " ")}
                      </label>
                      <span className="note tiny">{assumption.rationale ?? assumption.source ?? "Parámetro WACC"}</span>
                    </div>
                    <div style={{ width: 140, textAlign: "right" }}>
                      <input
                        id={`w-${key}`}
                        type="number"
                        step="0.001"
                        value={waccOverrides[key] ?? ""}
                        onChange={(e) => setWaccOverrides({ ...waccOverrides, [key]: e.target.value })}
                        style={{ textAlign: "right", fontWeight: 600 }}
                      />
                    </div>
                  </div>
                ))}
              </div>
              <div className="hr" />
              <div className="stat-label" style={{ marginBottom: 8 }}>Supuestos del DCF</div>
              <div className="stack" style={{ gap: 12 }}>
                {Object.entries(defaults?.assumptions ?? {}).map(([key, assumption]) => (
                  <div key={key} className="row between" style={{ alignItems: "center", gap: 10 }}>
                    <div style={{ flex: 1 }}>
                      <label htmlFor={`d-${key}`} style={{ fontSize: 12, fontWeight: 600, display: "block" }}>
                        {key.replace(/_/g, " ")}
                      </label>
                      <span className="note tiny">{assumption.rationale ?? assumption.source ?? "Supuesto"}</span>
                    </div>
                    <div style={{ width: 150, textAlign: "right" }}>
                      <input
                        id={`d-${key}`}
                        type="number"
                        step="0.0001"
                        value={overrides[key] ?? ""}
                        onChange={(e) => setOverrides({ ...overrides, [key]: e.target.value })}
                        style={{ textAlign: "right", fontWeight: 600 }}
                      />
                    </div>
                  </div>
                ))}
              </div>
              <div style={{ marginTop: 18 }}>
                <button type="submit" className="btn btn-primary" style={{ width: "100%" }} disabled={calculating}>
                  {calculating ? "Recalculando modelo…" : "Recalcular valorización"}
                </button>
              </div>
            </form>
          </CardBody>
        </Card>

        <Card>
          <CardHead title="Resultados y puente EV → Equity" />
          <CardBody>
            {result && (
              <dl className="stack" style={{ gap: 10, margin: 0 }}>
                <Row label="Valor presente explícito (PV)" value={fmtMoney(result.pv_explicit, result.currency)} />
                <Row
                  label="Valor terminal (PV)"
                  value={fmtMoney(result.terminal.present_value, result.currency)}
                />
                <Row
                  label="Enterprise Value (EV)"
                  value={fmtMoney(result.enterprise_value, result.currency)}
                />
                <Row label="(−) Deuda neta" value={fmtMoney(result.net_debt, result.currency)} />
                <Row label="(−) Interés minoritario" value={fmtMoney(result.minority_interest, result.currency)} />
                <Row label="(+) Asociadas e inversiones" value={fmtMoney(result.associates, result.currency)} />
                <div className="hr" />
                <Row
                  label="Valor patrimonial (Equity Value)"
                  value={fmtMoney(result.equity_value, result.currency)}
                />
                <Row label="Acciones usadas por valor unitario" value={fmtNumber(result.shares_outstanding, 0)} />
                <Row
                  label={result.level === "no_concluyente" ? "Valor por acción (punto central, no concluyente)" : "Valor por acción"}
                  value={result.value_per_share !== null ? fmtMoney(result.value_per_share, result.currency) : "—"}
                />
                <Row
                  label="Precio de mercado actual"
                  value={result.current_price !== null ? fmtMoney(result.current_price, result.currency) : "—"}
                />
              </dl>
            )}
            {result?.checks.some((c) => c.code !== "review_note") && (
              <div style={{ marginTop: 16 }}>
                <div className="stat-label" style={{ marginBottom: 6 }}>Advertencias del modelo</div>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.5, display: "grid", gap: 6 }}>
                  {result.checks.filter((c) => c.code !== "review_note").map((chk, idx) => (
                    <li key={`${chk.code}-${idx}`} style={{ color: chk.level === "error" ? "var(--negative)" : "inherit" }}>
                      {chk.message}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </CardBody>
        </Card>
      </div>

      {scenarios && scenarios.scenarios.length > 0 && (
        <div className="section">
          <SectionTitle title="Análisis de escenarios" hint="Pesimista, Base y Optimista" />
          <div className="grid cols-3">
            {scenarios.scenarios.map((sc) => (
              <Card key={sc.name}>
                <CardHead title={sc.name} aside={sc.upside !== null ? <Badge tone={sc.upside >= 0 ? "ok" : "error"}>{fmtPct(sc.upside)}</Badge> : undefined} />
                <CardBody>
                  <p className="note" style={{ minHeight: 36, marginBottom: 12 }}>{sc.description}</p>
                  <div className="stat-label">Valor por acción</div>
                  <div style={{ fontSize: 20, fontWeight: 700, margin: "4px 0 12px" }}>
                    {sc.value_per_share !== null ? fmtMoney(sc.value_per_share, scenarios.currency) : "—"}
                  </div>
                  <div className="row between small">
                    <span className="note">WACC: {sc.wacc !== null ? fmtPct(sc.wacc) : "—"}</span>
                    <span className="note">g: {sc.terminal_growth !== null ? fmtPct(sc.terminal_growth) : "—"}</span>
                  </div>
                </CardBody>
              </Card>
            ))}
          </div>
        </div>
      )}

      {sensitivity.length > 0 && (
        <div className="section">
          <SectionTitle title="Sensibilidad de valorización" hint="WACC vs. Crecimiento perpetuo (g)" />
          {sensitivity.map((matrix) => (
            <Card key={`${matrix.row_param}-${matrix.col_param}`}>
              <CardHead
                title={`${matrix.row_label} vs. ${matrix.col_label}`}
                aside={<span className="note tiny">Métrica: {matrix.metric}</span>}
              />
              <CardBody flush>
                <DataTable
                  columns={[matrix.row_label, ...matrix.col_values.map((v) => fmtPct(v))]}
                  rows={matrix.row_values.map((rv, ri) => [
                    <span key="rv" style={{ fontWeight: 600 }}>
                      {fmtPct(rv)}
                    </span>,
                    ...matrix.values[ri].map((cell, ci) => {
                      const isBase =
                        matrix.base_cell && matrix.base_cell[0] === ri && matrix.base_cell[1] === ci;
                      return (
                        <span
                          key={ci}
                          style={{
                            fontWeight: isBase ? 700 : 400,
                            color: isBase ? "var(--accent)" : "inherit",
                            background: isBase ? "var(--surface)" : undefined,
                            padding: isBase ? "2px 6px" : undefined,
                            borderRadius: 4,
                          }}
                        >
                          {cell !== null ? fmtMoney(cell, result?.currency, { compact: true }) : "—"}
                        </span>
                      );
                    }),
                  ])}
                />
              </CardBody>
            </Card>
          ))}
        </div>
      )}

      {result?.methodology && (
        <p className="note" style={{ marginTop: 24 }}>
          <strong>Metodología:</strong> {result.methodology}
        </p>
      )}
    </>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="row between" style={{ alignItems: "baseline", gap: 16 }}>
      <dt className="note" style={{ margin: 0 }}>
        {label}
      </dt>
      <dd className="small" style={{ margin: 0, textAlign: "right", fontWeight: 500 }}>
        {value}
      </dd>
    </div>
  );
}

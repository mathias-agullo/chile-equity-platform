import { Link } from "react-router-dom";
import { api } from "../api";
import {
  Badge,
  Callout,
  Card,
  CardBody,
  CardHead,
  Empty,
  ErrorBox,
  Loading,
  PageHeader,
  Stat,
  useAsync,
} from "../components/ui";
import { useCompany } from "../company";
import { fmtAge, fmtDate, fmtDateTime, fmtMoney, fmtNumber, fmtShares } from "../format";

export default function Profile() {
  const { ticker, company } = useCompany();
  const summary = useAsync(() => api.summary(ticker), [ticker]);

  if (!ticker) return <Empty>Seleccione una empresa en la barra superior.</Empty>;

  return (
    <>
      <PageHeader
        kicker="Perfil de empresa"
        title={company?.name ?? ticker}
        lede={company?.legal_name}
        actions={
          <>
            <Link className="btn" to="/estados">
              Estados financieros
            </Link>
            <Link className="btn btn-primary" to="/valorizacion">
              Valorización
            </Link>
          </>
        }
      />

      <div className="row wrap" style={{ marginBottom: 18 }}>
        <Badge tone="neutral">{ticker}</Badge>
        {company && <Badge tone="neutral">{company.sector}</Badge>}
        {company && <Badge tone="neutral">{company.industry}</Badge>}
        {company?.is_financial && <Badge tone="info">institución financiera</Badge>}
        {company && <Badge tone="neutral">reporta en {company.reporting_currency}</Badge>}
        {company?.rut_verified ? (
          <Badge tone="ok">RUT verificado</Badge>
        ) : (
          <Badge tone="warning">RUT no verificado</Badge>
        )}
      </div>

      {summary.loading && <Loading />}
      {summary.error && <ErrorBox message={summary.error} onRetry={summary.reload} />}

      {summary.data && (
        <>
          <div className="grid cols-4">
            <Card>
              <Stat
                label="Ingresos últimos 12 meses"
                value={fmtMoney(summary.data.latest_period?.revenue, summary.data.latest_period?.currency, { compact: true })}
                sub={summary.data.latest_period ? `Ejercicio ${summary.data.latest_period.fiscal_year}` : "Sin estados"}
                tone="accent"
                small
                title={fmtMoney(summary.data.latest_period?.revenue, summary.data.latest_period?.currency)}
              />
            </Card>
            <Card>
              <Stat
                label="EBITDA"
                value={fmtMoney(summary.data.latest_period?.ebitda, summary.data.latest_period?.currency, { compact: true })}
                sub="EBIT + D&A; — si no está disponible"
                small
                title={fmtMoney(summary.data.latest_period?.ebitda, summary.data.latest_period?.currency)}
              />
            </Card>
            <Card>
              <Stat
                label="Utilidad atribuible"
                value={fmtMoney(summary.data.latest_period?.net_income, summary.data.latest_period?.currency, { compact: true })}
                small
                tone={
                  (summary.data.latest_period?.net_income ?? 0) < 0 ? "negative" : "positive"
                }
                title={fmtMoney(summary.data.latest_period?.net_income, summary.data.latest_period?.currency)}
              />
            </Card>
            <Card>
              <Stat
                label={
                  summary.data.latest_period?.net_debt_includes_leases
                    ? "Deuda neta (incluye pasivos por arrendamientos)"
                    : "Deuda neta"
                }
                value={fmtMoney(summary.data.latest_period?.net_debt, summary.data.latest_period?.currency, { compact: true })}
                small
                title={fmtMoney(summary.data.latest_period?.net_debt, summary.data.latest_period?.currency)}
              />
            </Card>
          </div>

          <div className="section grid cols-2">
            <Card>
              <CardHead
                title="Identificación"
                aside={<Badge tone="info">catálogo curado</Badge>}
              />
              <CardBody>
                <dl className="stack" style={{ gap: 10, margin: 0 }}>
                  <Row label="Razón social" value={company?.legal_name ?? "—"} />
                  <Row
                    label="RUT"
                    value={
                      company?.rut
                        ? `${company.rut}${company.rut_verified ? " · verificado" : " · no verificado"}`
                        : "no informado"
                    }
                  />
                  <Row label="Bolsa" value={company?.exchange ?? "—"} />
                  <Row label="Sector" value={company?.sector ?? "—"} />
                  <Row label="Industria" value={company?.industry ?? "—"} />
                  <Row label="Grupo industrial" value={company?.industry_group ?? "—"} />
                  <Row label="Moneda de reporte" value={company?.reporting_currency ?? "—"} />
                  <Row
                    label="Sitio web"
                    value={
                      company?.website ? (
                        <a href={company.website} target="_blank" rel="noreferrer">
                          {company.website.replace(/^https?:\/\//, "")}
                        </a>
                      ) : (
                        "—"
                      )
                    }
                  />
                </dl>
              </CardBody>
            </Card>

            <Card>
              <CardHead
                title="Datos de mercado"
                aside={
                  summary.data.market?.as_of ? (
                    <span className="note tiny">al {fmtDate(summary.data.market.as_of)}</span>
                  ) : undefined
                }
              />
              <CardBody>
                {summary.data.market ? (
                  <dl className="stack" style={{ gap: 10, margin: 0 }}>
                    <Row
                      label="Precio"
                      value={`${fmtNumber(summary.data.market.price, 2)} ${summary.data.market.currency ?? ""}`}
                    />
                    <Row
                      label="Capitalización"
                      value={fmtMoney(summary.data.market.market_cap, summary.data.market.currency, { compact: true })}
                    />
                    {summary.data.market.market_cap_note && (
                      <p className="note">{summary.data.market.market_cap_note}</p>
                    )}
                    <Row
                      label="Acciones en circulación"
                      value={fmtShares(summary.data.market.shares_outstanding)}
                    />
                    <Row
                      label="Rango 52 semanas"
                      value={`${fmtNumber(summary.data.market.week52_low, 2)} – ${fmtNumber(
                        summary.data.market.week52_high,
                        2,
                      )}`}
                    />
                    <Row
                      label="Beta (referencia)"
                      value={fmtNumber(summary.data.market.beta, 2)}
                    />
                    <Row label="Fuente" value={summary.data.market.source ?? "—"} />
                  </dl>
                ) : (
                  <div className="empty">Sin cotización cargada para esta empresa.</div>
                )}
                {summary.data.market?.beta_note && (
                  <p className="note" style={{ marginTop: 12 }}>
                    {summary.data.market.beta_note}
                  </p>
                )}
              </CardBody>
            </Card>
          </div>

          <div className="section grid cols-2">
            <Card>
              <CardHead title="Descripción del negocio" />
              <CardBody>
                <p style={{ fontSize: 13, lineHeight: 1.6 }}>{company?.description || "Sin descripción."}</p>
                {company?.notes && company.notes.length > 0 && (
                  <>
                    <div className="hr" />
                    <div className="stat-label" style={{ marginBottom: 6 }}>
                      Factores estructurales
                    </div>
                    <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, lineHeight: 1.6 }}>
                      {company.notes.map((note) => (
                        <li key={note}>{note}</li>
                      ))}
                    </ul>
                  </>
                )}
              </CardBody>
            </Card>

            <Card>
              <CardHead
                title="Calidad de datos"
                aside={
                  <Badge
                    tone={
                      (summary.data.quality.score ?? 0) >= 85
                        ? "ok"
                        : (summary.data.quality.score ?? 0) >= 65
                          ? "warning"
                          : "error"
                    }
                  >
                    score {fmtNumber(summary.data.quality.score, 1)}/100
                  </Badge>
                }
              />
              <CardBody>
                <div className="row wrap" style={{ gap: 8, marginBottom: 12 }}>
                  <Badge tone="error">{summary.data.quality.summary.error ?? 0} errores</Badge>
                  <Badge tone="warning">{summary.data.quality.summary.warning ?? 0} advertencias</Badge>
                  <Badge tone="info">{summary.data.quality.summary.info ?? 0} observaciones</Badge>
                  <span className="note">
                    {summary.data.quality.periods_checked} períodos anuales verificados
                  </span>
                </div>
                {summary.data.quality.issues.length === 0 ? (
                  <p className="note">Sin observaciones automáticas.</p>
                ) : (
                  <ul style={{ margin: 0, paddingLeft: 0, listStyle: "none", display: "grid", gap: 8 }}>
                    {summary.data.quality.issues.slice(0, 8).map((issue, index) => (
                      <li key={`${issue.code}-${index}`} className="row" style={{ alignItems: "flex-start", gap: 8 }}>
                        <Badge tone={issue.level === "error" ? "error" : issue.level === "warning" ? "warning" : "info"}>
                          {issue.level}
                        </Badge>
                        <span className="small">{issue.message}</span>
                      </li>
                    ))}
                  </ul>
                )}
                <div className="hr" />
                <div className="grid cols-2" style={{ gap: 10 }}>
                  <div>
                    <div className="stat-label">Estados financieros</div>
                    <div className="small mono">{fmtDateTime(summary.data.freshness.statements_last_update)}</div>
                    <div className="note tiny">
                      {fmtAge(summary.data.freshness.statements_age_days)} ·{" "}
                      {summary.data.freshness.statements_source ?? "sin fuente"}
                    </div>
                  </div>
                  <div>
                    <div className="stat-label">Precios</div>
                    <div className="small mono">{fmtDateTime(summary.data.freshness.prices_last_update)}</div>
                    <div className="note tiny">{fmtAge(summary.data.freshness.prices_age_days)}</div>
                  </div>
                </div>
              </CardBody>
            </Card>
          </div>

          {company?.is_financial && (
            <div className="section">
              <Callout tone="info">
                <strong>Tratamiento específico.</strong> Esta empresa es una institución
                financiera. EBITDA, deuda neta/EBITDA, liquidez corriente y rotaciones no son
                aplicables; el DCF de flujo libre está deshabilitado. La valorización requerirá
                un modelo DDM o Excess Return, aún no implementado.
              </Callout>
            </div>
          )}
        </>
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

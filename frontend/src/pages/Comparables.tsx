import { api } from "../api";
import { Card, CardBody, DataTable, ErrorBox, Loading, PageHeader, SectionTitle, useAsync } from "../components/ui";
import { useCompany } from "../company";
import { fmtPct, fmtX } from "../format";

export default function Comparables() {
  const { ticker } = useCompany();
  const { data, loading, error } = useAsync(
    () => (ticker ? api.comparables(ticker) : Promise.resolve(null)),
    [ticker],
  );

  if (!ticker) return <div className="empty">Seleccione una empresa en la barra superior.</div>;

  const rows = data?.rows ?? [];
  const industry = rows.find((r) => r.ticker === data?.base)?.industry_group;

  return (
    <>
      <PageHeader
        kicker="Comparables"
        title="Comparables sectoriales"
        lede="Múltiplos, endeudamiento y rentabilidad entre emisores del catálogo con datos observados."
      />
      {loading && <Loading label="Cargando comparables del sector…" />}
      {error && <ErrorBox message={error} />}

      {!loading && data && (
        <div className="section">
          <SectionTitle title={`Grupo: ${industry ?? "—"}`} hint={`${rows.length} empresas en la muestra`} />
          <Card>
            <CardBody flush>
              <DataTable
                columns={["Empresa", "Moneda", "Ejercicio", "Crec. ingresos", "Margen EBITDA", "ROE", "Deuda neta / EBITDA", "P/E", "P/B", "EV/EBITDA"]}
                rows={rows.map((r) => [
                  <span key="n" style={{ fontWeight: r.ticker === data.base ? 700 : 500 }}>
                    {r.name} {r.ticker === data.base && "(actual)"}
                  </span>,
                  r.currency ?? "—",
                  r.fiscal_year ?? "—",
                  fmtPct(r.revenue_growth),
                  fmtPct(r.ebitda_margin),
                  fmtPct(r.roe),
                  fmtX(r.net_debt_ebitda),
                  fmtX(r.pe),
                  fmtX(r.pb),
                  fmtX(r.ev_ebitda),
                ])}
              />
            </CardBody>
          </Card>
          {data.notes.map((n) => (
            <p key={n} className="note">{n}</p>
          ))}
        </div>
      )}
    </>
  );
}

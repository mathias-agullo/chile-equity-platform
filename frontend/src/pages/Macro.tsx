import { api } from "../api";
import { Card, CardBody, DataTable, ErrorBox, Loading, PageHeader, SectionTitle, Stat, useAsync } from "../components/ui";
import { useCompany } from "../company";
import { fmtDate, fmtNumber } from "../format";

export default function Macro() {
  const { ticker, company } = useCompany();
  const summary = useAsync(() => api.macroSummary(), []);
  const context = useAsync(() => (ticker ? api.macroContext(ticker) : Promise.resolve(null)), [ticker]);

  return (
    <>
      <PageHeader
        kicker="Macroeconomía"
        title="Contexto macroeconómico"
        lede="TPM, UF, dólar, IPC, IMACEC y otras series, con su fuente y fecha de observación."
      />
      {(summary.loading || context.loading) && <Loading label="Cargando variables macro…" />}
      {summary.error && <ErrorBox message={summary.error} onRetry={summary.reload} />}
      {context.error && <ErrorBox message={context.error} onRetry={context.reload} />}

      {summary.data && (
        <div className="section">
          <SectionTitle title="Indicadores principales" hint="Último valor publicado" />
          <div className="grid cols-3">
            {summary.data.series.map((item) => (
              <Card key={item.code}>
                <Stat
                  label={`${item.label}${item.official ? "" : " · secundaria"}`}
                  value={item.value === null ? "—" : `${fmtNumber(item.value, 2)} ${item.unit}`}
                  small
                  sub={
                    item.date
                      ? `${fmtDate(item.date)} · ${item.source ?? "sin fuente"}${item.stale ? " · desactualizado" : ""}`
                      : "Sin observación"
                  }
                  tone={item.stale ? undefined : "accent"}
                />
              </Card>
            ))}
          </div>
          <p className="note" style={{ marginTop: 12 }}>{summary.data.source_note}</p>
        </div>
      )}

      {context.data && (
        <div className="section">
          <SectionTitle title={`Relaciones macro para ${company?.name ?? ticker}`} />
          <Card>
            <CardBody flush>
              <DataTable
                columns={["Indicador", "Último valor", "Fecha", "Canal", "Relación"]}
                rows={context.data.indicators.map((i) => [
                  i.label,
                  i.value === null ? "—" : `${fmtNumber(i.value, 2)} ${i.unit}`,
                  fmtDate(i.date),
                  i.channel,
                  i.note,
                ])}
              />
            </CardBody>
          </Card>
          <p className="note">{context.data.caveat}</p>
        </div>
      )}
    </>
  );
}

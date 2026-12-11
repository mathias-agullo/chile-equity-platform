import { api, type ReportBlock } from "../api";
import { Badge, Card, CardBody, CardHead, DataTable, ErrorBox, Loading, PageHeader, useAsync } from "../components/ui";
import { useCompany } from "../company";
import { fmtDateTime } from "../format";

const KIND: Record<string, string> = {
  fact: "Hecho",
  calculation: "Cálculo",
  assumption: "Supuesto",
  analysis: "Opinión analítica",
  warning: "Advertencia",
};

function Block({ block }: { block: ReportBlock }) {
  return (
    <div style={{ marginBottom: 12 }}>
      {KIND[block.kind] && <Badge tone={block.kind === "warning" ? "warning" : "neutral"}>{KIND[block.kind]}</Badge>}
      {block.text && <p style={{ margin: "4px 0", lineHeight: 1.6 }}>{block.text}</p>}
      {block.items.length > 0 && (
        <ul>
          {block.items.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      )}
      {block.table && <DataTable columns={block.table.columns} rows={block.table.rows} />}
      {block.evidence.length > 0 && <p className="note tiny">Evidencia: {block.evidence.join("; ")}</p>}
    </div>
  );
}

export default function Reports() {
  const { ticker, company } = useCompany();
  const { data, loading, error } = useAsync(
    () => (ticker ? api.report(ticker) : Promise.resolve(null)),
    [ticker],
  );

  if (!ticker) return <div className="empty">Seleccione una empresa en la barra superior.</div>;

  return (
    <>
      <PageHeader
        kicker="Informes"
        title={`Informe ejecutivo · ${company?.name ?? ticker}`}
        lede="Informe por secciones con hechos, cálculos, supuestos y opiniones diferenciados. Exportable a PDF y Excel."
        actions={
          <>
            <a className="btn" href={`/api/companies/${ticker}/report/pdf`} target="_blank" rel="noreferrer">
              Descargar PDF
            </a>
            <a className="btn btn-primary" href={`/api/companies/${ticker}/report/excel`} target="_blank" rel="noreferrer">
              Descargar Excel
            </a>
          </>
        }
      />
      {loading && <Loading label="Generando informe…" />}
      {error && <ErrorBox message={error} />}
      {!loading && data && (
        <>
          <p className="note">
            Generado el {fmtDateTime(data.generated_at)}. {data.disclaimer}
          </p>
          {data.sections.map((section) => (
            <div key={section.id} className="section">
              <Card>
                <CardHead title={section.title} />
                <CardBody>
                  {section.blocks.map((block, i) => (
                    <Block key={i} block={block} />
                  ))}
                </CardBody>
              </Card>
            </div>
          ))}
        </>
      )}
    </>
  );
}

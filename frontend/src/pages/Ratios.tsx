import { useState } from "react";
import { api, type MetricOut } from "../api";
import { Card, CardBody, CardHead, DataTable, Empty, ErrorBox, Loading, PageHeader, Segmented, useAsync } from "../components/ui";
import { useCompany } from "../company";
import { fmtMoney, fmtNumber, fmtPct, fmtX } from "../format";

const CATEGORIES = [
  { value: "todos", label: "Todos" },
  { value: "profitability", label: "Rentabilidad" },
  { value: "liquidity", label: "Liquidez" },
  { value: "leverage", label: "Endeudamiento" },
  { value: "efficiency", label: "Eficiencia" },
  { value: "growth", label: "Crecimiento" },
];

function format(m: MetricOut | undefined, currency: string | undefined) {
  if (!m) return "—";
  if (m.status === "not_applicable") return "n/a";
  if (m.value === null) return "—";
  if (m.unit === "%") return fmtPct(m.value);
  if (m.unit === "x") return fmtX(m.value);
  if (m.unit === "currency") return fmtMoney(m.value, currency, { compact: true });
  return fmtNumber(m.value, 1);
}

export default function Ratios() {
  const { ticker, company } = useCompany();
  const [category, setCategory] = useState("todos");
  const { data, loading, error } = useAsync(
    () => (ticker ? api.ratios(ticker) : Promise.resolve(null)),
    [ticker],
  );

  if (!ticker) return <div className="empty">Seleccione una empresa en la barra superior.</div>;

  const ratios = (data ?? []).filter((r) => category === "todos" || r.category === category);
  const years = [...new Set((data ?? []).flatMap((r) => r.values.map((v) => v.fiscal_year)))]
    .filter((y): y is number => y !== null)
    .sort();

  return (
    <>
      <PageHeader
        kicker="Indicadores"
        title={company?.name ?? ticker}
        lede="Ratios calculados de forma determinística. Pase el cursor sobre un valor ausente para ver el motivo."
      />
      <div style={{ marginBottom: 18 }}>
        <Segmented value={category} options={CATEGORIES} onChange={setCategory} ariaLabel="Categoría de indicadores" />
      </div>
      <Card>
        <CardHead title="Indicadores financieros" aside={<span className="note">{ratios.length} indicadores</span>} />
        <CardBody flush>
          {loading && <Loading label="Calculando ratios…" />}
          {error && <ErrorBox message={error} />}
          {!loading && !error && ratios.length === 0 && <Empty>No hay indicadores en esta categoría.</Empty>}
          {!loading && !error && ratios.length > 0 && (
            <DataTable
              columns={["Indicador", ...years.map(String)]}
              rows={ratios.map((ratio) => [
                <div key="info">
                  <div style={{ fontWeight: 600 }}>{ratio.label}</div>
                  <div className="note tiny">{ratio.formula}</div>
                </div>,
                ...years.map((year) => {
                  const m = ratio.values.find((v) => v.fiscal_year === year);
                  return (
                    <span key={year} title={m?.reason ?? undefined}>
                      {format(m, company?.reporting_currency)}
                    </span>
                  );
                }),
              ])}
              note="— = dato no disponible o no calculable; n/a = indicador no aplicable al sector."
            />
          )}
        </CardBody>
      </Card>
    </>
  );
}

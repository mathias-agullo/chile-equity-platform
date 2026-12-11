import { useState } from "react";
import { api } from "../api";
import { Card, CardBody, CardHead, DataTable, Empty, ErrorBox, Loading, PageHeader, Segmented, useAsync } from "../components/ui";
import { useCompany } from "../company";
import { fmtMoney, fmtNumber } from "../format";

const STATEMENTS = [
  { value: "IS", label: "Estado de resultados" },
  { value: "BS", label: "Balance general" },
  { value: "CF", label: "Flujo de efectivo" },
];

const PERIODS = [
  { value: "annual", label: "Anuales" },
  { value: "quarterly", label: "Trimestrales" },
];

export default function Statements() {
  const { ticker, company } = useCompany();
  const [statement, setStatement] = useState("IS");
  const [periodType, setPeriodType] = useState("annual");
  const { data, loading, error } = useAsync(
    () => (ticker ? api.statements(ticker, statement, periodType) : Promise.resolve(null)),
    [ticker, statement, periodType],
  );

  if (!ticker) return <div className="empty">Seleccione una empresa en la barra superior.</div>;

  const columns = data?.columns ?? [];
  const rows = data?.rows ?? [];

  return (
    <>
      <PageHeader
        kicker="Estados financieros"
        title={company?.name ?? ticker}
        lede="Estados normalizados al modelo canónico. Las partidas ausentes se muestran como no disponibles."
      />
      <div className="row wrap" style={{ gap: 14, marginBottom: 18 }}>
        <Segmented value={statement} options={STATEMENTS} onChange={setStatement} ariaLabel="Estado financiero" />
        <Segmented value={periodType} options={PERIODS} onChange={setPeriodType} ariaLabel="Frecuencia" />
      </div>
      <Card>
        <CardHead
          title={STATEMENTS.find((s) => s.value === statement)?.label}
          aside={
            <span className="note">
              Moneda: <strong>{data?.currency ?? company?.reporting_currency ?? "—"}</strong>
            </span>
          }
        />
        <CardBody flush>
          {loading && <Loading label="Cargando estados financieros…" />}
          {error && <ErrorBox message={error} />}
          {!loading && !error && rows.length === 0 && <Empty>No hay datos disponibles para esta vista.</Empty>}
          {!loading && !error && rows.length > 0 && (
            <DataTable
              columns={["Partida", ...columns.map((c) => c.label)]}
              rows={rows.map((row) => [
                <span key="label" title={row.formula ?? row.item} style={{ fontWeight: 500 }}>
                  {row.label}
                  {row.is_derived && <span className="note tiny"> (derivada)</span>}
                </span>,
                ...columns.map((c) => {
                  const value = row.values[c.period_id];
                  return (
                    <span key={c.period_id} title={row.source_labels[c.period_id] ?? undefined}>
                      {row.unit === "currency"
                        ? fmtMoney(value, data?.currency, { compact: true })
                        : fmtNumber(value, 2)}
                    </span>
                  );
                }),
              ])}
              note="Pase el cursor sobre una partida para ver su fórmula, o sobre un valor para ver el rótulo del proveedor."
            />
          )}
        </CardBody>
      </Card>
      {data?.notes.map((n) => (
        <p key={n} className="note">{n}</p>
      ))}
    </>
  );
}

import { api } from "../api";
import { Callout, Card, DataTable, ErrorBox, Loading, PageHeader, Stat, useAsync } from "../components/ui";
import { fmtFractionPct, fmtMoney, fmtNumber } from "../format";

export default function BankValuation({ ticker, name }: { ticker: string; name: string }) {
  const { data, loading, error } = useAsync(() => api.bankValuation(ticker), [ticker]);
  if (loading) return <Loading label="Calculando valorización del banco…" />;
  if (error || !data) return <ErrorBox message={error ?? "Sin datos"} />;

  const money = (value: number | null) => fmtMoney(value, data.currency, { decimals: 1 });

  return (
    <>
      <PageHeader
        kicker="Valorización"
        title={name}
        lede="Modelo de retorno en exceso para bancos: valor = patrimonio × (ROE − g) / (costo del patrimonio − g). Un banco vale más que su patrimonio solo si rinde más de lo que exige el inversionista."
      />

      {!data.supported && (
        <Callout tone="error">
          <strong>Valorización no disponible.</strong> {data.reason}
        </Callout>
      )}

      {data.supported && (
        <>
          <Callout tone="warning">
            {data.notes.map((note) => (
              <div key={note}>{note}</div>
            ))}
          </Callout>
          <div className="grid cols-4" style={{ margin: "20px 0" }}>
            <Card>
              <Stat label="Valor por acción" value={money(data.value_per_share)} sub={`Precio actual: ${money(data.current_price)}`} tone="accent" small />
            </Card>
            <Card>
              <Stat label="Rango" value={`${money(data.low)} – ${money(data.high)}`} sub="costo del patrimonio ±1 punto" small />
            </Card>
            <Card>
              <Stat label="Potencial" value={fmtFractionPct(data.upside)} tone={(data.upside ?? 0) >= 0 ? "positive" : "negative"} small />
            </Card>
            <Card>
              <Stat label="ROE promedio" value={fmtFractionPct(data.roe)} sub="últimos 3 años" small />
            </Card>
          </div>
          <Card>
            <DataTable
              caption={`Supuestos (patrimonio a diciembre de ${data.fiscal_year})`}
              columns={["Dato", "Valor"]}
              rows={[
                ["Valor libro por acción", money(data.book_value_per_share)],
                ["Referencia soberana nominal a 10 años (CLP)", fmtFractionPct(data.risk_free, 2)],
                ["Beta", fmtNumber(data.beta, 2)],
                ["Prima de mercado", fmtFractionPct(data.erp)],
                ["Costo del patrimonio", fmtFractionPct(data.cost_of_equity, 2)],
                ["Crecimiento perpetuo", fmtFractionPct(data.growth)],
                ...Object.entries(data.roe_by_year).map(([year, roe]) => [`ROE ${year}`, fmtFractionPct(roe)]),
              ]}
            />
          </Card>
        </>
      )}
    </>
  );
}

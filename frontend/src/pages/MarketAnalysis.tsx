import { api } from "../api";
import { TimeSeriesChart } from "../components/charts";
import { Badge, Card, CardBody, CardHead, DataTable, Empty, ErrorBox, Loading, PageHeader, SectionTitle, Stat, useAsync, Note } from "../components/ui";
import { useCompany } from "../company";
import { fmtDate, fmtMoney, fmtNumber, fmtPct, fmtX } from "../format";

function sample<T>(points: T[], max: number): T[] {
  if (points.length <= max) return points;
  const step = Math.ceil(points.length / max);
  return points.filter((_, index) => index % step === 0);
}

export default function MarketAnalysis() {
  const { ticker } = useCompany();
  const market = useAsync(() => (ticker ? api.market(ticker) : Promise.resolve(null)), [ticker]);
  const prices = useAsync(() => (ticker ? api.prices(ticker) : Promise.resolve(null)), [ticker]);

  const data = market.data;
  const snap = data?.snapshot;

  return (
    <>
      <PageHeader
        kicker="Mercado"
        title="Análisis bursátil y de precios"
        lede="Cotizaciones, retornos, volatilidad, beta contra un índice proxy y múltiplos corrientes."
      />
      {market.loading && <Loading label="Cargando datos de mercado…" />}
      {market.error && <ErrorBox message={market.error} onRetry={market.reload} />}
      {data && !data.available && <Empty>{data.reason}</Empty>}

      {!market.loading && snap && (
        <>
          <div className="grid cols-4" style={{ marginBottom: 20 }}>
            <Card>
              <Stat
                label="Precio de cierre"
                value={`${fmtNumber(snap.price, 2)} ${snap.currency ?? ""}`}
                sub={snap.as_of ? `al ${fmtDate(snap.as_of)} · ${snap.source ?? ""}` : "Sin cotización"}
                tone="accent"
                small
              />
            </Card>
            <Card>
              <Stat
                label="Rango 52 semanas"
                value={`${fmtNumber(snap.week52_low, 0)} – ${fmtNumber(snap.week52_high, 0)}`}
                small
              />
            </Card>
            <Card>
              <Stat
                label="Capitalización bursátil"
                value={fmtMoney(snap.market_cap, snap.currency, { compact: true })}
                small
              />
            </Card>
            <Card>
              <Stat label="Beta estimada" value={fmtNumber(snap.beta, 2)} sub={`Volumen 30d: ${fmtNumber(snap.volume_avg_30d, 0)}`} small />
            </Card>
          </div>

          {snap.market_cap_note && <Note>{snap.market_cap_note}</Note>}

          {snap.beta_note && (
            <Note>
              {snap.beta_note} La valorización puede usar un supuesto de 1,0 en vez de esta estimación.
            </Note>
          )}

          <div className="section grid cols-2">
            <Card>
              <CardHead title="Rendimientos históricos" />
              <CardBody flush>
                <DataTable
                  columns={["Ventana", "Acumulado", "Anualizado", "Volatilidad", "Sharpe"]}
                  rows={(data.returns ?? []).map((r) => [
                    r.window,
                    fmtPct(r.total_return),
                    fmtPct(r.annualized_return),
                    fmtPct(r.annualized_volatility),
                    fmtNumber(r.sharpe, 2),
                  ])}
                />
              </CardBody>
            </Card>
            <Card>
              <CardHead title="Múltiplos corrientes" />
              <CardBody flush>
                <DataTable
                  columns={["Múltiplo", "Valor", "Observación"]}
                  rows={(data.multiples ?? []).map((m) => [m.label, fmtX(m.value), m.reason ?? m.basis])}
                />
              </CardBody>
            </Card>
          </div>

          <div className="section">
            <SectionTitle title="Precio ajustado" />
            <Card>
              <CardBody>
                {prices.error && <ErrorBox message={prices.error} onRetry={prices.reload} />}
                {prices.data?.available && (
                  <TimeSeriesChart
                    data={sample(prices.data.points, 400).map((p) => ({ date: p.date, price: p.adj_close }))}
                    series={[{ key: "price", label: "Precio ajustado", color: "var(--ink)", kind: "area" }]}
                    yFormat={(v) => fmtNumber(v, 0)}
                    tickFormatter={(v) => v.slice(2, 7)}
                    format={(v) => fmtNumber(v, 1)}
                  />
                )}
              </CardBody>
            </Card>
          </div>

          <p className="note">
            <Badge tone="warning">Proxy no oficial</Badge> {data.benchmark?.note}
          </p>
        </>
      )}
    </>
  );
}

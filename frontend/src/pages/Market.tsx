import { useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";
import { TimeSeriesChart } from "../components/charts";
import {
  Badge,
  Card,
  CardBody,
  CardHead,
  DataTable,
  ErrorBox,
  Loading,
  PageHeader,
  SectionTitle,
  Stat,
  useAsync,
} from "../components/ui";
import { useCompany } from "../company";
import { fmtDate, fmtNumber, fmtPct } from "../format";

function sample<T>(points: T[], max: number): T[] {
  if (points.length <= max) return points;
  const step = Math.ceil(points.length / max);
  return points.filter((_, index) => index % step === 0);
}

function macroValue(code: string, value: number | null, unit: string): string {
  if (value === null) return "—";
  if (code === "uf" || code === "dolar" || code === "euro" || code === "utm") {
    return `${fmtNumber(value, 2)} ${unit}`;
  }
  if (code === "libra_cobre") return `${fmtNumber(value, 2)} ${unit}`;
  return `${fmtNumber(value, 2)}${unit === "%" ? "%" : ""}`;
}

export default function Market() {
  const navigate = useNavigate();
  const { companies: list, select, loading } = useCompany();
  const macro = useAsync(() => api.macroSummary(), []);
  const benchmark = useAsync(() => api.benchmark(), []);

  const chartData = useMemo(() => {
    const points = benchmark.data?.points ?? [];
    return sample(points, 420).map((point) => ({
      date: point.date,
      level: point.level,
    }));
  }, [benchmark.data]);

  const withData = list.filter((company) => company.periods_available > 0);
  const financial = list.filter((company) => company.is_financial);

  return (
    <>
      <PageHeader
        kicker="Inicio"
        title="Resumen de mercado"
        lede="Panorama de cobertura, indicadores macroeconómicos y acceso directo a cada emisor. Cada cifra declara su fuente y fecha; los datos ausentes no se completan."
      />

      <div className="grid cols-4">
        <Card>
          <Stat label="Empresas en catálogo" value={list.length} sub={`${withData.length} con estados cargados`} tone="accent" />
        </Card>
        <Card>
          <Stat
            label="Instituciones financieras"
            value={financial.length}
            sub="Excluidas del DCF de flujo libre"
          />
        </Card>
        <Card>
          <Stat
            label="Serie macro"
            value={macro.data ? macro.data.series.length : "—"}
            sub="TPM, UF, dólar, IPC, IMACEC y otros"
          />
        </Card>
        <Card>
          <Stat
            label="Benchmark"
            value={benchmark.data?.available ? "Proxy" : "—"}
            sub="Índice equiponderado propio, no oficial"
            small
          />
        </Card>
      </div>

      <div className="section">
        <SectionTitle title="Indicadores macroeconómicos" hint="Último valor publicado por serie" />
        {macro.loading && <Loading />}
        {macro.error && <ErrorBox message={macro.error} onRetry={macro.reload} />}
        {macro.data && (
          <div className="grid cols-3">
            {macro.data.series.map((item) => (
              <Card key={item.code}>
                <Stat
                  label={`${item.label}${item.official ? "" : " · secundaria"}`}
                  value={macroValue(item.code, item.value, item.unit)}
                  small
                  sub={
                    item.date
                      ? `${fmtDate(item.date)} · ${item.source ?? "sin fuente"}${
                          item.stale ? " · desactualizado" : ""
                        }`
                      : "Sin observación"
                  }
                  tone={item.stale ? undefined : "accent"}
                  title={item.stale ? "La serie está fuera de la ventana de actualización esperada." : undefined}
                />
              </Card>
            ))}
          </div>
        )}
        {macro.data && <p className="note" style={{ marginTop: 10 }}>{macro.data.source_note}</p>}
      </div>

      <div className="section">
        <SectionTitle title="Benchmark de mercado" hint="Nivel del índice proxy equiponderado" />
        <Card>
          <CardHead
            title={benchmark.data?.name ?? "Índice proxy"}
            aside={<Badge tone="warning">No oficial</Badge>}
          />
          <CardBody>
            {benchmark.loading && <Loading label="Cargando serie del índice…" />}
            {benchmark.error && <ErrorBox message={benchmark.error} onRetry={benchmark.reload} />}
            {benchmark.data && !benchmark.data.available && (
              <div className="empty">No hay precios suficientes para construir el índice.</div>
            )}
            {benchmark.data?.available && (
              <TimeSeriesChart
                data={chartData}
                series={[{ key: "level", label: "Nivel", color: "var(--ink)", kind: "area" }]}
                yFormat={(value) => fmtNumber(value, 0)}
                tickFormatter={(value) => value.slice(2, 7)}
                format={(value) => fmtNumber(value, 1)}
              />
            )}
            <p className="note" style={{ marginTop: 8 }}>
              Yahoo Finance no publica la serie del IPSA. El benchmark se construye con los
              retornos diarios de las empresas del catálogo, por lo que es una referencia
              interna y no un índice oficial de la Bolsa de Santiago.
            </p>
          </CardBody>
        </Card>
      </div>

      <div className="section">
        <SectionTitle title="Cobertura del catálogo" hint="Seleccione una empresa para analizarla" />
        <Card>
          <CardBody flush>
            {loading && <Loading />}
            <DataTable
              columns={[
                "Empresa",
                "Ticker",
                "Sector",
                "Industria",
                "Períodos",
                "Último período",
                "Moneda",
                "Estado",
              ]}
              rows={list.map((company) => [
                <button
                  key={company.ticker}
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ padding: 0, fontWeight: 600, color: "var(--ink)" }}
                  onClick={() => {
                    select(company.ticker);
                    navigate("/perfil");
                  }}
                >
                  {company.name}
                </button>,
                company.ticker.replace(".SN", ""),
                company.sector,
                company.industry,
                company.periods_available,
                company.last_period ?? "—",
                company.reporting_currency,
                company.periods_available > 0 ? (
                  <Badge key="ok" tone="ok">
                    con datos
                  </Badge>
                ) : (
                  <Badge key="missing" tone="warning">
                    sin datos
                  </Badge>
                ),
              ])}
              note="La cobertura corresponde a los períodos anuales efectivamente almacenados en la base de datos, no a una promesa de cobertura."
            />
          </CardBody>
        </Card>
      </div>

      <p className="note" style={{ marginTop: 16 }}>
        Porcentajes en puntos porcentuales ({fmtPct(15.2)} = 15,2%). Montos en la moneda de
        reporte de cada emisor. Fuente de precios: Yahoo Finance. Fuente macro: mindicador.cl
        (agregador; sustituible por el Banco Central con credenciales).
      </p>
    </>
  );
}

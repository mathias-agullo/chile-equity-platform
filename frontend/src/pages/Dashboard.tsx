import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type DCFResult } from "../api";
import { useCompany } from "../company";
import { Badge, Card, DataTable, Note, PageHeader, Stat } from "../components/ui";
import { fmtFractionPct, fmtMoney, fmtRange, fmtUpsideRange } from "../format";

type Valued = Pick<DCFResult, "currency" | "current_price" | "value_per_share" | "upside" | "low" | "high" | "level">;
type Row =
  | { supported: boolean; short_reason: string | null; result: Valued | null }
  | { error: string };

export default function Dashboard() {
  const { companies, ticker, select } = useCompany();
  const navigate = useNavigate();
  const [rows, setRows] = useState<Record<string, Row>>({});

  useEffect(() => {
    let alive = true;
    // Los bancos tienen su propio modelo; se traduce a la misma forma que el DCF.
    const bankRow = async (ticker: string): Promise<Row> => {
      const bank = await api.bankValuation(ticker);
      return {
        supported: bank.supported,
        short_reason: bank.reason,
        result: bank.supported ? { ...bank, currency: bank.currency ?? "CLP", level: "orientativa" } : null,
      };
    };
    (async () => {
      // De a una: cada valorización es un cálculo completo en el servidor.
      for (const { ticker, is_financial } of companies) {
        const row: Row = await (is_financial ? bankRow(ticker) : api.runDcf(ticker, {}, {}))
          .catch((err: unknown) => ({ error: err instanceof Error ? err.message : "Error" }));
        if (!alive) return;
        setRows((prev) => ({ ...prev, [ticker]: row }));
      }
    })();
    return () => {
      alive = false;
    };
  }, [companies]);

  const items = companies.map((company) => {
    const row = rows[company.ticker];
    const found = row && "result" in row ? row.result : null;
    const result = found?.value_per_share != null ? found : null;
    const firm = result?.level === "orientativa";
    const reason = !row
      ? ""
      : "error" in row
        ? row.error
        : result
          ? ""
          : found
            ? "La deuda supera el valor calculado del negocio."
            : (row.short_reason ?? "");
    return {
      company,
      row,
      result,
      found,
      reason,
      value: !result
        ? "—"
        : firm
          ? fmtMoney(result.value_per_share, result.currency)
          : fmtRange(result.low, result.high, result.currency),
      upside: !result
        ? "—"
        : firm
          ? fmtFractionPct(result.upside)
          : fmtUpsideRange(result.low, result.high, result.current_price),
      // Primero las orientativas (de mayor a menor), después no concluyentes y sin valorización.
      order: !result ? 2 : firm ? 0 : 1,
      point: firm ? (result.upside ?? 0) : 0,
    };
  });
  items.sort((a, b) => a.order - b.order || b.point - a.point);

  const chosen = items.find((i) => i.company.ticker === ticker);
  const done = items.filter((i) => i.row).length;
  const count = (order: number) => items.filter((i) => i.row && i.order === order).length;

  const badge = (row: Row | undefined, order: number) =>
    !row ? (
      "…"
    ) : order === 0 ? (
      <Badge tone="info">Orientativa</Badge>
    ) : order === 1 ? (
      <Badge tone="warning">No concluyente</Badge>
    ) : (
      <Badge>Sin valorización</Badge>
    );

  return (
    <>
      <PageHeader
        kicker="Dashboard"
        title="Valorizaciones de un vistazo"
        lede="Valor por acción con los supuestos por defecto (DCF; retorno en exceso para bancos) frente al precio de mercado, con su nivel de confianza."
      />

      {chosen && (
        <Card>
          <div className="card-body">
            <label htmlFor="dashboard-company" className="stat-label">
              Elegir empresa
            </label>
            <select
              id="dashboard-company"
              value={ticker}
              onChange={(event) => select(event.target.value)}
              style={{ display: "block", minWidth: 260, margin: "6px 0 14px" }}
            >
              {companies.map((item) => (
                <option key={item.ticker} value={item.ticker}>
                  {item.name}
                </option>
              ))}
            </select>
            <div className="grid cols-3">
              <Stat
                label="Precio"
                value={chosen.found ? fmtMoney(chosen.found.current_price, chosen.found.currency) : "—"}
                small
              />
              <Stat label="Valor por acción" value={chosen.value} small />
              <Stat label="Potencial" value={chosen.upside} small />
            </div>
            <p style={{ margin: "12px 0" }}>
              {badge(chosen.row, chosen.order)} {chosen.reason}
            </p>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <button type="button" className="btn btn-primary" onClick={() => navigate("/valorizacion")}>
                Ver valorización
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => navigate("/perfil")}>
                Ver perfil
              </button>
              <button type="button" className="btn btn-ghost" onClick={() => navigate("/estados")}>
                Ver estados financieros
              </button>
            </div>
          </div>
        </Card>
      )}

      <div className="grid cols-3" style={{ margin: "20px 0" }}>
        <Card>
          <Stat label="Orientativas" value={count(0)} sub={`de ${companies.length} empresas`} />
        </Card>
        <Card>
          <Stat label="No concluyentes" value={count(1)} />
        </Card>
        <Card>
          <Stat
            label="Sin valorización"
            value={count(2)}
            sub={done < companies.length ? `calculando ${done}/${companies.length}…` : undefined}
          />
        </Card>
      </div>

      <Note>
        Ninguna cifra es una recomendación: la beta y la prima de mercado son en parte supuestos genéricos.
        El detalle de cada una está en su valorización.
      </Note>

      <Card>
        <DataTable
          columns={["Empresa", "Precio", "Valor por acción", "Potencial", "Confianza"]}
          rows={items.map(({ company, row, found, value, upside, order, reason }) => [
            <button
              type="button"
              className="btn btn-ghost"
              onClick={() => {
                select(company.ticker);
                window.scrollTo({ top: 0, behavior: "smooth" });
              }}
            >
              {company.name}
            </button>,
            found ? fmtMoney(found.current_price, found.currency) : "—",
            value,
            upside,
            <div style={{ whiteSpace: "normal", textAlign: "left" }}>
              {badge(row, order)}
              {reason && <div style={{ marginTop: 4 }}>{reason}</div>}
            </div>,
          ])}
        />
      </Card>
    </>
  );
}

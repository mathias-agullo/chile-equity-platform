import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Badge,
  Card,
  CardBody,
  DataTable,
  Empty,
  PageHeader,
} from "../components/ui";
import { useCompany } from "../company";

export default function Explorer() {
  const { companies, select, loading } = useCompany();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [sector, setSector] = useState("todos");
  const [group, setGroup] = useState("todos");

  const sectors = useMemo(
    () => Array.from(new Set(companies.map((c) => c.sector))).sort(),
    [companies],
  );
  const groups = useMemo(
    () => Array.from(new Set(companies.map((c) => c.industry_group))).sort(),
    [companies],
  );

  const filtered = companies.filter((company) => {
    const text = `${company.name} ${company.legal_name} ${company.ticker} ${company.industry}`.toLowerCase();
    return (
      text.includes(query.toLowerCase()) &&
      (sector === "todos" || company.sector === sector) &&
      (group === "todos" || company.industry_group === group)
    );
  });

  const open = (ticker: string) => {
    select(ticker);
    navigate("/perfil");
  };

  return (
    <>
      <PageHeader
        kicker="Explorador"
        title="Explorador de empresas"
        lede="Catálogo curado de emisores chilenos. La cobertura y la moneda de reporte provienen de los datos cargados; no se asume que una empresa tenga series completas."
      />

      <Card>
        <CardBody>
          <div className="row wrap" style={{ gap: 14 }}>
            <div className="field" style={{ flex: "1 1 260px" }}>
              <label htmlFor="search">Buscar</label>
              <input
                id="search"
                type="text"
                placeholder="Nombre, ticker o industria"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
            </div>
            <div className="field" style={{ flex: "0 1 200px" }}>
              <label htmlFor="sector">Sector</label>
              <select id="sector" value={sector} onChange={(event) => setSector(event.target.value)}>
                <option value="todos">Todos</option>
                {sectors.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
            <div className="field" style={{ flex: "0 1 220px" }}>
              <label htmlFor="group">Grupo industrial</label>
              <select id="group" value={group} onChange={(event) => setGroup(event.target.value)}>
                <option value="todos">Todos</option>
                {groups.map((item) => (
                  <option key={item} value={item}>
                    {item}
                  </option>
                ))}
              </select>
            </div>
            <div className="field" style={{ flex: "0 0 auto", alignSelf: "flex-end" }}>
              <span className="field-hint">
                {filtered.length} de {companies.length} empresas
              </span>
            </div>
          </div>
        </CardBody>
      </Card>

      <div className="section">
        <Card>
          <CardBody flush>
            {loading && <div className="loading">Cargando catálogo…</div>}
            {!loading && filtered.length === 0 && (
              <div style={{ padding: 16 }}>
                <Empty>No hay empresas que coincidan con los filtros.</Empty>
              </div>
            )}
            {filtered.length > 0 && (
              <DataTable
                columns={[
                  "Empresa",
                  "Ticker",
                  "Sector",
                  "Industria",
                  "Grupo",
                  "Períodos",
                  "Cobertura",
                  "Moneda",
                  "Tipo",
                ]}
                rows={filtered.map((company) => [
                  <button
                    key={company.ticker}
                    type="button"
                    className="btn btn-ghost btn-sm"
                    style={{ padding: 0, fontWeight: 600, color: "var(--ink)" }}
                    onClick={() => open(company.ticker)}
                  >
                    {company.name}
                  </button>,
                  company.ticker.replace(".SN", ""),
                  company.sector,
                  company.industry,
                  company.industry_group,
                  company.periods_available,
                  company.first_period && company.last_period
                    ? `${company.first_period} – ${company.last_period}`
                    : "sin datos",
                  company.reporting_currency,
                  company.is_financial ? (
                    <Badge key="fin" tone="info">
                      financiera
                    </Badge>
                  ) : (
                    <Badge key="non" tone="neutral">
                      no financiera
                    </Badge>
                  ),
                ])}
                note="Haga clic en el nombre para abrir el perfil. Las instituciones financieras se analizan con indicadores específicos y quedan excluidas del DCF de flujo libre."
              />
            )}
          </CardBody>
        </Card>
      </div>
    </>
  );
}

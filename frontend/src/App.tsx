import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useCompany } from "./company";
import Comparables from "./pages/Comparables";
import Dashboard from "./pages/Dashboard";
import Explorer from "./pages/Explorer";
import Market from "./pages/Market";
import MarketAnalysis from "./pages/MarketAnalysis";
import Macro from "./pages/Macro";
import Profile from "./pages/Profile";
import Ratios from "./pages/Ratios";
import Reports from "./pages/Reports";
import Statements from "./pages/Statements";
import Valuation from "./pages/Valuation";

interface NavItem {
  to: string;
  label: string;
  end?: boolean;
}

const NAV: NavItem[] = [
  { to: "/", label: "Dashboard", end: true },
  { to: "/resumen", label: "Resumen de mercado" },
  { to: "/empresas", label: "Explorador de empresas" },
  { to: "/perfil", label: "Perfil" },
  { to: "/estados", label: "Estados financieros" },
  { to: "/indicadores", label: "Indicadores" },
  { to: "/mercado", label: "Análisis bursátil" },
  { to: "/valorizacion", label: "Valorización" },
  { to: "/comparables", label: "Comparables" },
  { to: "/macro", label: "Macro" },
  { to: "/informes", label: "Informes" },
];

function Rail({
  open,
  onClose,
  collapsed,
  onToggle,
}: {
  open: boolean;
  onClose: () => void;
  collapsed: boolean;
  onToggle: () => void;
}) {
  return (
    <nav className={`rail${open ? " open" : ""}`} aria-label="Secciones de la plataforma">
      <div className="brand">
        <div className="brand-mark">
          <span>
            Análisis Financiero
            <span className="brand-sub" style={{ display: "block", marginTop: 4 }}>
              Empresas chilenas · datos trazables
            </span>
          </span>
        </div>
      </div>
      <button
        type="button"
        className="rail-toggle"
        aria-expanded={!collapsed}
        aria-label={collapsed ? "Expandir el menú" : "Contraer el menú"}
        title={collapsed ? "Expandir el menú" : "Contraer el menú"}
        onClick={onToggle}
      >
        <span aria-hidden="true">{collapsed ? "»" : "«"}</span>
        <span className="rail-text">Contraer menú</span>
      </button>
      <div className="nav">
        <div className="nav-label">Navegación</div>
        {NAV.map((item, position) => (
          <NavLink key={item.to} to={item.to} end={item.end} onClick={onClose} title={item.label}>
            <span className="nav-index" aria-hidden="true">
              {String(position + 1).padStart(2, "0")}
            </span>
            <span className="rail-text">{item.label}</span>
          </NavLink>
        ))}
      </div>
      <div className="rail-footer">
        <strong>Nota metodológica</strong>
        <br />
        Los cálculos son determinísticos y trazables. Un dato faltante se muestra como no
        disponible; nunca se reemplaza por cero. La IA es un módulo opcional, no un requisito.
      </div>
    </nav>
  );
}

export default function App() {
  const { companies, ticker, select, company } = useCompany();
  const [open, setOpen] = useState(false);
  const location = useLocation();
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("menu-contraido") === "1");

  useEffect(() => {
    localStorage.setItem("menu-contraido", collapsed ? "1" : "0");
  }, [collapsed]);

  useEffect(() => {
    setOpen(false);
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  return (
    <div className={`app${collapsed ? " collapsed" : ""}`}>
      <a className="skip-link" href="#contenido">
        Saltar al contenido
      </a>
      <Rail
        open={open}
        onClose={() => setOpen(false)}
        collapsed={collapsed}
        onToggle={() => setCollapsed((value) => !value)}
      />
      <div className="main">
        <header className="topbar">
          <button
            type="button"
            className="btn btn-ghost mobile-nav-toggle"
            aria-expanded={open}
            aria-controls="contenido"
            onClick={() => setOpen((value) => !value)}
          >
            <span aria-hidden="true">☰</span> Menú
          </button>
          <span className="topbar-title">Plataforma de análisis</span>
          <span className="topbar-spacer" />
          <div className="company-picker">
            <label htmlFor="company-select">Empresa</label>
            <select
              id="company-select"
              value={ticker}
              onChange={(event) => select(event.target.value)}
              disabled={!companies.length}
              style={{ minWidth: 230 }}
            >
              {companies.map((item) => (
                <option key={item.ticker} value={item.ticker}>
                  {item.name} · {item.ticker.replace(".SN", "")}
                </option>
              ))}
            </select>
          </div>
          {company && (
            <span className="badge badge-neutral" title="Moneda de reporte de los estados financieros">
              {company.reporting_currency}
            </span>
          )}
        </header>
        <main className="content" id="contenido" tabIndex={-1}>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/resumen" element={<Market />} />
            <Route path="/empresas" element={<Explorer />} />
            <Route path="/perfil" element={<Profile />} />
            <Route path="/estados" element={<Statements />} />
            <Route path="/indicadores" element={<Ratios />} />
            <Route path="/mercado" element={<MarketAnalysis />} />
            <Route path="/valorizacion" element={<Valuation key={ticker} />} />
            <Route path="/comparables" element={<Comparables />} />
            <Route path="/macro" element={<Macro />} />
            <Route path="/informes" element={<Reports />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function NotFound(): ReactNode {
  return (
    <div className="empty">
      Sección no encontrada. Use la navegación lateral para volver a una vista disponible.
    </div>
  );
}

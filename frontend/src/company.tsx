import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type Company } from "./api";

interface CompanyState {
  companies: Company[];
  loading: boolean;
  error: string | null;
  ticker: string;
  company: Company | null;
  select: (ticker: string) => void;
}

const CompanyContext = createContext<CompanyState | null>(null);
const STORAGE_KEY = "cfp.ticker";

export function CompanyProvider({ children }: { children: ReactNode }) {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [ticker, setTicker] = useState<string>(() => localStorage.getItem(STORAGE_KEY) ?? "");

  useEffect(() => {
    let alive = true;
    api
      .companies()
      .then((list) => {
        if (!alive) return;
        setCompanies(list);
        setError(null);
        if (list.length) {
          const stored = localStorage.getItem(STORAGE_KEY);
          const valid = list.some((c) => c.ticker === stored);
          if (!valid) {
            const preferred = list.find((c) => c.periods_available > 0) ?? list[0];
            setTicker(preferred.ticker);
            localStorage.setItem(STORAGE_KEY, preferred.ticker);
          } else if (stored) {
            setTicker(stored);
          }
        }
      })
      .catch((err: unknown) => {
        if (alive) setError(err instanceof Error ? err.message : "No se pudo cargar el catálogo.");
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, []);

  const select = (value: string) => {
    setTicker(value);
    localStorage.setItem(STORAGE_KEY, value);
  };

  const company = useMemo(
    () => companies.find((c) => c.ticker === ticker) ?? null,
    [companies, ticker],
  );

  return (
    <CompanyContext.Provider value={{ companies, loading, error, ticker, company, select }}>
      {children}
    </CompanyContext.Provider>
  );
}

export function useCompany(): CompanyState {
  const value = useContext(CompanyContext);
  if (!value) throw new Error("useCompany debe usarse dentro de CompanyProvider");
  return value;
}

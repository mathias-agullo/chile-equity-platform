import { useEffect, useState, type ReactNode } from "react";
import type { AssumptionKind } from "../api";

/* ------------------------------------------------------------------ hooks */

export interface AsyncState<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  reload: () => void;
}

/** Carga datos y cancela la actualización si el componente se desmonta. */
export function useAsync<T>(loader: () => Promise<T>, deps: unknown[]): AsyncState<T> {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [nonce, setNonce] = useState(0);
  useEffect(() => {
    let alive = true; // una por petición: la respuesta atrasada se descarta
    setLoading(true);
    setError(null);
    loader()
      .then((value) => {
        if (alive) {
          setData(value);
          setLoading(false);
        }
      })
      .catch((err: unknown) => {
        if (alive) {
          setError(err instanceof Error ? err.message : "Error inesperado");
          setLoading(false);
        }
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce]);

  return { data, loading, error, reload: () => setNonce((n) => n + 1) };
}

/* --------------------------------------------------------------- primitives */

export function Card({
  children,
  className = "",
  as: Tag = "section",
}: {
  children: ReactNode;
  className?: string;
  as?: "section" | "div" | "article";
}) {
  return <Tag className={`card ${className}`.trim()}>{children}</Tag>;
}

export function CardHead({
  title,
  aside,
  id,
}: {
  title: ReactNode;
  aside?: ReactNode;
  id?: string;
}) {
  return (
    <div className="card-head">
      <h3 id={id}>{title}</h3>
      {aside}
    </div>
  );
}

export function CardBody({ children, flush = false }: { children: ReactNode; flush?: boolean }) {
  return <div className={`card-body${flush ? " flush" : ""}`}>{children}</div>;
}

export function Stat({
  label,
  value,
  sub,
  tone,
  small = false,
  title,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  tone?: "positive" | "negative" | "accent";
  small?: boolean;
  title?: string;
}) {
  return (
    <div className="stat" data-tone={tone} title={title}>
      <div className="stat-label">{label}</div>
      <div className={`stat-value${small ? " sm" : ""}`}>{value}</div>
      {sub && <div className="stat-sub">{sub}</div>}
    </div>
  );
}

const KIND_LABEL: Record<AssumptionKind, string> = {
  observed: "dato observado",
  computed: "cálculo",
  assumption_default: "supuesto",
  manual_assumption: "supuesto manual",
  user_input: "entrada usuario",
};

export function KindBadge({ kind }: { kind: AssumptionKind }) {
  return <span className={`badge badge-${kind}`}>{KIND_LABEL[kind] ?? kind}</span>;
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "ok" | "warning" | "error" | "info";
}) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export function PageHeader({
  kicker,
  title,
  lede,
  actions,
}: {
  kicker?: string;
  title: ReactNode;
  lede?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="page-head">
      <div>
        {kicker && <div className="page-kicker">{kicker}</div>}
        <h1>{title}</h1>
        {lede && <p className="page-lede">{lede}</p>}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function SectionTitle({ title, hint, id }: { title: string; hint?: string; id?: string }) {
  return (
    <div className="section-title">
      <h2 id={id}>{title}</h2>
      {hint && <span>{hint}</span>}
    </div>
  );
}

export function Loading({ label = "Cargando datos…" }: { label?: string }) {
  return (
    <div className="loading" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      {label}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="error-box" role="alert">
      <div className="row between wrap">
        <span>{message}</span>
        {onRetry && (
          <button type="button" className="btn btn-sm" onClick={onRetry}>
            Reintentar
          </button>
        )}
      </div>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

export function Note({ children }: { children: ReactNode }) {
  return <p className="note">{children}</p>;
}

export function NoteBlock({ children }: { children: ReactNode }) {
  return <div className="note-block">{children}</div>;
}

export function Callout({
  children,
  tone = "info",
}: {
  children: ReactNode;
  tone?: "info" | "warning" | "error";
}) {
  return (
    <div className="callout" data-tone={tone}>
      <div>{children}</div>
    </div>
  );
}

export function Field({
  label,
  hint,
  htmlFor,
  children,
}: {
  label: string;
  hint?: string;
  htmlFor?: string;
  children: ReactNode;
}) {
  return (
    <div className="field">
      <label htmlFor={htmlFor}>{label}</label>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </div>
  );
}

export function Segmented<T extends string>({
  value,
  options,
  onChange,
  ariaLabel,
}: {
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  ariaLabel: string;
}) {
  return (
    <div className="segmented" role="group" aria-label={ariaLabel}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={value === option.value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/* ------------------------------------------------------------------ tables */

export function DataTable({
  columns,
  rows,
  caption,
  note,
  className = "",
}: {
  columns: ReactNode[];
  rows: ReactNode[][];
  caption?: string;
  note?: string;
  className?: string;
}) {
  return (
    <div className="table-wrap">
      <table className={`data ${className}`.trim()}>
        {caption && <caption>{caption}</caption>}
        <thead>
          <tr>
            {columns.map((column, index) => (
              <th key={index} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) =>
                cellIndex === 0 ? (
                  <th key={cellIndex} scope="row">
                    {cell}
                  </th>
                ) : (
                  <td key={cellIndex}>{cell}</td>
                ),
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {note && <div className="table-scroll-note">{note}</div>}
    </div>
  );
}

export function ScaleNote({ text }: { text: string }) {
  return <p className="note tiny">{text}</p>;
}

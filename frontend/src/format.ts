/** Formato numérico es-CL.
 *  Convenciones del backend: porcentajes en puntos porcentuales (15.23 = 15,23%),
 *  múltiplos en "x", montos en la moneda de reporte de cada empresa. */

const nf = (decimals: number) =>
  new Intl.NumberFormat("es-CL", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });

export function fmtNumber(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return nf(decimals).format(value);
}

export function fmtPct(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${nf(decimals).format(value)}%`;
}

export function fmtPctPoints(value: number | null | undefined, decimals = 2): string {
  return fmtPct(value, decimals);
}

export function fmtX(value: number | null | undefined, decimals = 2): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${nf(decimals).format(value)}x`;
}

export function fmtSignedPct(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const sign = value > 0 ? "+" : "";
  return `${sign}${nf(decimals).format(value)}%`;
}

/** Monto con escala legible. compact: usa miles de millones / millones. */
export function fmtMoney(
  value: number | null | undefined,
  currency: string | null | undefined,
  options: { compact?: boolean; decimals?: number } = {},
): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const cur = currency ?? "";
  const abs = Math.abs(value);
  const sign = value < 0 ? "-" : "";
  // Precios por acción en USD: sin decimales se verían como 0.
  const decimals = options.decimals ?? (abs > 0 && abs < 1 ? 4 : abs > 0 && abs < 10 ? 2 : 0);

  if (options.compact) {
    if (abs >= 1e12) return `${sign}${cur} ${nf(2).format(abs / 1e12)} bill.`;
    if (abs >= 1e9) return `${sign}${cur} ${nf(2).format(abs / 1e9)} mil M`;
    if (abs >= 1e6) return `${sign}${cur} ${nf(1).format(abs / 1e6)} M`;
  }
  return `${sign}${cur} ${nf(decimals).format(abs)}`.trim();
}

export function fmtRange(low: number | null, high: number | null, currency: string): string {
  return `${low === null ? "sin valor" : fmtMoney(low, currency)} – ${fmtMoney(high, currency)}`;
}

/** Potencial en los dos extremos del rango. */
export function fmtUpsideRange(low: number | null, high: number | null, price: number | null): string {
  if (!price || high === null) return "—";
  const pct = (value: number) => fmtSignedPct((value / price - 1) * 100, 0);
  return `${low === null ? "sin valor" : pct(low)} a ${pct(high)}`;
}

export function fmtMoneyFull(value: number | null | undefined, currency: string | null | undefined): string {
  return fmtMoney(value, currency, { decimals: 0 });
}

export function fmtDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value.length <= 10 ? `${value}T00:00:00` : value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("es-CL", { day: "2-digit", month: "2-digit", year: "numeric" }).format(date);
}

export function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("es-CL", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

/** Convierte 0.1523 (fracción) a 15,23% sólo cuando el backend entrega fracción. */
export function fmtFractionPct(value: number | null | undefined, decimals = 1): string {
  if (value === null || value === undefined) return "—";
  return fmtPct(value * 100, decimals);
}

export function fmtShares(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  if (value >= 1e9) return `${nf(2).format(value / 1e9)} mil M acc.`;
  if (value >= 1e6) return `${nf(1).format(value / 1e6)} M acc.`;
  return `${nf(0).format(value)} acc.`;
}

export function fmtAge(days: number | null | undefined): string {
  if (days === null || days === undefined) return "sin registro";
  if (days <= 0) return "hoy";
  if (days === 1) return "hace 1 día";
  return `hace ${days} días`;
}

export function parseNumber(text: string): number | null {
  const clean = text.trim().replace(/\s/g, "").replace(/\./g, "").replace(",", ".");
  if (clean === "" || clean === "-") return null;
  const value = Number(clean);
  return Number.isFinite(value) ? value : null;
}

/** Interpreta un porcentaje escrito por el usuario y lo entrega en puntos. */
export function inputPct(value: number | null): string {
  if (value === null || value === undefined) return "";
  return nf(2).format(value);
}

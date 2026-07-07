// Presentation helpers: currency, percentages, dates, and P/L semantics.

export function formatCurrency(value: number, currency = "USD"): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    maximumFractionDigits: 2,
  }).format(value);
}

export function formatPercent(value: number, digits = 2): string {
  return `${value >= 0 ? "" : ""}${value.toFixed(digits)}%`;
}

export function formatNumber(value: number, digits = 2): string {
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }).format(value);
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Returns a semantic sign class name for P/L values. */
export function pnlTone(value: number | null | undefined): "pos" | "neg" | "flat" {
  if (value === null || value === undefined || value === 0) return "flat";
  return value > 0 ? "pos" : "neg";
}

export function formatMetric(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined) return "—";
  return formatNumber(value, digits);
}

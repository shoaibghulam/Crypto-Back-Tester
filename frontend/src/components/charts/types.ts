// View-model types + pure helpers shared across the chart components.
// No React / no lightweight-charts runtime import here so this stays cheap to
// import from anywhere (including server files that only need the types).

import type { LineData, LineWidth, UTCTimestamp } from "lightweight-charts";

/**
 * A buy/sell (or entry/exit) marker for the price pane. Structurally matches
 * lightweight-charts v5 `SeriesMarker<UTCTimestamp>` so it can be handed
 * straight to `createSeriesMarkers`. Vertical anchor is derived from the candle
 * at `time`, so only the time (not a price) is needed.
 */
export interface TradeMarker {
  time: UTCTimestamp;
  position: "aboveBar" | "belowBar" | "inBar";
  shape: "circle" | "square" | "arrowUp" | "arrowDown";
  color: string;
  text?: string;
}

/**
 * An indicator line drawn on the price pane (SMA / EMA / a single BB band …).
 * `data` uses lightweight-charts line points ({ time, value }) already keyed to
 * UNIX-second time so it can be passed directly to `series.setData`.
 */
export interface LineOverlay {
  /** Stable identity for the overlay (used as React key by callers). */
  id: string;
  /** Legend label shown in the series title. */
  title?: string;
  /** Line color; falls back to the accent token when omitted. */
  color?: string;
  /** 1–4 per lightweight-charts; defaults to 2. */
  lineWidth?: LineWidth;
  data: LineData<UTCTimestamp>[];
}

/**
 * Convert an ISO-8601 timestamp (as returned by the backend, e.g. Candle.open_time
 * and EquityPoint.time) to a lightweight-charts UNIX-second time. Intraday data
 * must use UTCTimestamp (seconds), not a business-day string.
 */
export function toChartTime(iso: string): UTCTimestamp {
  return Math.floor(Date.parse(iso) / 1000) as UTCTimestamp;
}

/**
 * Derive a translucent rgba() variant of a hex token color. Returns rgba (not
 * color-mix/oklch) because lightweight-charts' color parser only accepts
 * hex/rgb/rgba/hsl, so area/baseline fills stay tied to chartTokens.
 */
export function withAlpha(color: string, percent: number): string {
  // lightweight-charts' color parser understands rgba() but NOT color-mix()/oklch.
  // chartTokens are hex (#RRGGBB), so convert hex → rgba with the given opacity.
  const clamped = Math.max(0, Math.min(100, percent)) / 100;
  const hex = color.replace("#", "");
  if (hex.length === 6) {
    const r = parseInt(hex.slice(0, 2), 16);
    const g = parseInt(hex.slice(2, 4), 16);
    const b = parseInt(hex.slice(4, 6), 16);
    return `rgba(${r}, ${g}, ${b}, ${clamped})`;
  }
  // Already rgb()/named/other — best-effort passthrough.
  return color;
}

// Barrel for the chart components. Consumers should `dynamic()`-import the
// concrete charts with `{ ssr: false }`; these re-exports keep call sites tidy.

export { default as ChartContainer, ChartPlaceholder } from "./ChartContainer";
export type { ChartContainerProps, ChartDraw } from "./ChartContainer";

export { default as CandlestickChart, tradesToMarkers } from "./CandlestickChart";
export type { CandlestickChartProps } from "./CandlestickChart";

export { default as EquityCurveChart } from "./EquityCurveChart";
export type { EquityCurveChartProps } from "./EquityCurveChart";

export { default as DrawdownChart, deriveDrawdown } from "./DrawdownChart";
export type { DrawdownChartProps } from "./DrawdownChart";

export { default as PerformanceBarChart } from "./PerformanceBarChart";
export type { PerformanceBarChartProps } from "./PerformanceBarChart";

export { toChartTime, withAlpha } from "./types";
export type { LineOverlay, TradeMarker } from "./types";

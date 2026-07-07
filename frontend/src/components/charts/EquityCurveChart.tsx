"use client";

// Equity-over-time as a v5 Area series (`chart.addSeries(AreaSeries, …)`).
// Fills derive from the accent token via withAlpha (rgba) so they never drift.

import { useCallback } from "react";
import {
  AreaSeries,
  type AreaData,
  type IChartApi,
  type UTCTimestamp,
} from "lightweight-charts";
import type { EquityPoint } from "@/types/backtest";
import { chartTokens } from "@/utils/tokens";
import ChartContainer, { ChartPlaceholder } from "./ChartContainer";
import { toChartTime, withAlpha } from "./types";

export interface EquityCurveChartProps {
  data: EquityPoint[];
  height?: number;
  className?: string;
}

function toAreaData(data: EquityPoint[]): AreaData<UTCTimestamp>[] {
  return data
    .map((p) => ({ time: toChartTime(p.time), value: p.equity }))
    .sort((a, b) => (a.time as number) - (b.time as number));
}

export default function EquityCurveChart({
  data,
  height = 240,
  className,
}: EquityCurveChartProps) {
  const draw = useCallback(
    (chart: IChartApi) => {
      const series = chart.addSeries(AreaSeries, {
        lineColor: chartTokens.accent,
        topColor: withAlpha(chartTokens.accent, 35),
        bottomColor: withAlpha(chartTokens.accent, 2),
        lineWidth: 2,
        priceLineVisible: false,
      });
      series.setData(toAreaData(data));
      chart.timeScale().fitContent();

      return () => chart.removeSeries(series);
    },
    [data],
  );

  if (data.length === 0) {
    return (
      <ChartPlaceholder
        height={height}
        className={className}
        label="No equity data"
      />
    );
  }

  return <ChartContainer draw={draw} height={height} className={className} />;
}

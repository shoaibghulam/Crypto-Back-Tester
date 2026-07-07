"use client";

// Drawdown depth as a v5 Baseline series (`chart.addSeries(BaselineSeries, …)`)
// anchored at 0. Drawdown is always <= 0, so it renders in the "bottom" (red)
// band; the baseline series expresses "below zero" cleanly.

import { useCallback } from "react";
import {
  BaselineSeries,
  type BaselineData,
  type IChartApi,
  type UTCTimestamp,
} from "lightweight-charts";
import type { EquityPoint } from "@/types/backtest";
import { chartTokens } from "@/utils/tokens";
import ChartContainer, { ChartPlaceholder } from "./ChartContainer";
import { toChartTime, withAlpha } from "./types";

export interface DrawdownChartProps {
  data: EquityPoint[];
  height?: number;
  className?: string;
}

/**
 * Compute percent drawdown from an equity curve: track the running peak and
 * express each point as (equity - peak) / peak * 100. Values are <= 0 (0 at a
 * new high, negative while under water). Output is sorted ascending by time.
 */
export function deriveDrawdown(
  equity: EquityPoint[],
): { time: UTCTimestamp; value: number }[] {
  let peak = -Infinity;
  const out: { time: UTCTimestamp; value: number }[] = [];

  for (const point of equity) {
    peak = Math.max(peak, point.equity);
    const drawdown =
      peak > 0 ? ((point.equity - peak) / peak) * 100 : 0;
    out.push({ time: toChartTime(point.time), value: drawdown });
  }

  return out.sort((a, b) => (a.time as number) - (b.time as number));
}

export default function DrawdownChart({
  data,
  height = 200,
  className,
}: DrawdownChartProps) {
  const draw = useCallback(
    (chart: IChartApi) => {
      const series = chart.addSeries(BaselineSeries, {
        baseValue: { type: "price", price: 0 },
        // Above 0 is effectively unused (drawdown never exceeds 0); keep it faint.
        topLineColor: chartTokens.up,
        topFillColor1: withAlpha(chartTokens.up, 10),
        topFillColor2: withAlpha(chartTokens.up, 2),
        // Below 0 is the meaningful region — emphasize the negative depth in red.
        bottomLineColor: chartTokens.down,
        bottomFillColor1: withAlpha(chartTokens.down, 4),
        bottomFillColor2: withAlpha(chartTokens.down, 30),
        priceFormat: { type: "percent" },
        priceLineVisible: false,
      });
      series.setData(deriveDrawdown(data) as BaselineData<UTCTimestamp>[]);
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
        label="No drawdown data"
      />
    );
  }

  return <ChartContainer draw={draw} height={height} className={className} />;
}

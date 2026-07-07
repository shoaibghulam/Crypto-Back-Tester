"use client";

// Candlestick price pane with optional buy/sell markers and indicator line
// overlays. Built on the v5 factory API: `chart.addSeries(CandlestickSeries, …)`
// / `addSeries(LineSeries, …)`, markers via the `createSeriesMarkers` primitive
// (v4's `series.setMarkers` was removed).

import { useCallback } from "react";
import {
  CandlestickSeries,
  LineSeries,
  createSeriesMarkers,
  type CandlestickData,
  type IChartApi,
  type SeriesMarker,
  type UTCTimestamp,
} from "lightweight-charts";
import type { Candle } from "@/types/candle";
import type { Trade } from "@/types/backtest";
import { chartTokens } from "@/utils/tokens";
import ChartContainer, { ChartPlaceholder } from "./ChartContainer";
import { toChartTime, type LineOverlay, type TradeMarker } from "./types";

export interface CandlestickChartProps {
  candles: Candle[];
  markers?: TradeMarker[];
  overlays?: LineOverlay[];
  height?: number;
  className?: string;
}

// lightweight-charts requires strictly ascending, de-duplicated time order.
function candlesToSeries(candles: Candle[]): CandlestickData<UTCTimestamp>[] {
  return candles
    .map((c) => ({
      time: toChartTime(c.open_time),
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }))
    .sort((a, b) => (a.time as number) - (b.time as number));
}

/**
 * Map engine trades to price-pane markers. A long trade buys at entry (green,
 * below the bar, arrow up) and sells at exit (red, above the bar, arrow down);
 * a short inverts both. Open trades (no exit_time) contribute only the entry.
 * Result is sorted ascending as required by `createSeriesMarkers`.
 */
export function tradesToMarkers(trades: Trade[]): TradeMarker[] {
  const markers: TradeMarker[] = [];

  for (const t of trades) {
    const isLong = t.side === "long";

    markers.push({
      time: toChartTime(t.entry_time),
      position: isLong ? "belowBar" : "aboveBar",
      shape: isLong ? "arrowUp" : "arrowDown",
      color: isLong ? chartTokens.up : chartTokens.down,
      text: isLong ? "Buy" : "Sell",
    });

    if (t.exit_time) {
      markers.push({
        time: toChartTime(t.exit_time),
        position: isLong ? "aboveBar" : "belowBar",
        shape: isLong ? "arrowDown" : "arrowUp",
        color: isLong ? chartTokens.down : chartTokens.up,
        text: isLong ? "Sell" : "Buy",
      });
    }
  }

  return markers.sort((a, b) => (a.time as number) - (b.time as number));
}

export default function CandlestickChart({
  candles,
  markers,
  overlays,
  height = 480,
  className,
}: CandlestickChartProps) {
  const draw = useCallback(
    (chart: IChartApi) => {
      const candleSeries = chart.addSeries(CandlestickSeries, {
        upColor: chartTokens.up,
        downColor: chartTokens.down,
        borderVisible: false,
        wickUpColor: chartTokens.up,
        wickDownColor: chartTokens.down,
      });
      candleSeries.setData(candlesToSeries(candles));

      // Indicator overlays are plain line series on the same (price) pane.
      const overlaySeries = (overlays ?? []).map((ov) => {
        const line = chart.addSeries(LineSeries, {
          color: ov.color ?? chartTokens.accent,
          lineWidth: ov.lineWidth ?? 2,
          title: ov.title,
          priceLineVisible: false,
          lastValueVisible: false,
        });
        line.setData(ov.data);
        return line;
      });

      // v5 markers primitive attaches to the candle series; time-only anchor.
      if (markers && markers.length > 0) {
        createSeriesMarkers(
          candleSeries,
          markers as SeriesMarker<UTCTimestamp>[],
        );
      }

      chart.timeScale().fitContent();

      return () => {
        overlaySeries.forEach((s) => chart.removeSeries(s));
        chart.removeSeries(candleSeries); // also drops the attached markers
      };
    },
    [candles, markers, overlays],
  );

  if (candles.length === 0) {
    return (
      <ChartPlaceholder
        height={height}
        className={className}
        label="No candles for this range"
      />
    );
  }

  return <ChartContainer draw={draw} height={height} className={className} />;
}

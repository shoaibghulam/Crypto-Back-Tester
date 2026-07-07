"use client";

// Reusable shell every lightweight-charts view mounts into. It owns the v5
// chart lifecycle so the concrete charts stay tiny:
//   - creates the chart once with the shared dark theme (chartTokens)
//   - keeps it sized to its box via a ResizeObserver (never fixed px → no CLS)
//   - delegates all series wiring to a `draw` callback
//   - always calls `chart.remove()` on unmount (SSR-safe: this file is a Client
//     Component and is meant to be loaded via `dynamic(..., { ssr: false })`).

import { useEffect, useRef, useState } from "react";
import {
  ColorType,
  createChart,
  CrosshairMode,
  type ChartOptions,
  type DeepPartial,
  type IChartApi,
} from "lightweight-charts";
import { chartTokens, cn } from "@/utils/tokens";

/**
 * Renders series into the live chart. May return a cleanup that tears down
 * whatever it created (series + marker primitives); the cleanup runs before the
 * next `draw` and on unmount. Callers should memoize `draw` on their data deps.
 */
export type ChartDraw = (chart: IChartApi) => void | (() => void);

export interface ChartContainerProps {
  draw: ChartDraw;
  /** Reserved height in px; kept stable to avoid layout shift. */
  height?: number;
  className?: string;
  /** Option overrides merged over the dark-theme defaults. */
  options?: DeepPartial<ChartOptions>;
}

const DEFAULT_HEIGHT = 320;

function baseOptions(width: number, height: number): DeepPartial<ChartOptions> {
  return {
    // Transparent background lets the surrounding surface token show through.
    layout: {
      background: { type: ColorType.Solid, color: chartTokens.background },
      textColor: chartTokens.text,
      attributionLogo: false,
    },
    grid: {
      vertLines: { color: chartTokens.grid },
      horzLines: { color: chartTokens.grid },
    },
    rightPriceScale: { borderColor: chartTokens.border },
    timeScale: {
      borderColor: chartTokens.border,
      timeVisible: true,
      secondsVisible: false,
    },
    crosshair: { mode: CrosshairMode.Normal },
    autoSize: false, // we drive width via ResizeObserver for precise control
    width,
    height,
  };
}

export default function ChartContainer({
  draw,
  height = DEFAULT_HEIGHT,
  className,
  options,
}: ChartContainerProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const [ready, setReady] = useState(false);

  // Create the chart exactly once, wire the ResizeObserver, and tear it all
  // down on unmount. `ready` gates the draw effect so it runs after creation.
  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;

    const chart = createChart(
      container,
      baseOptions(container.clientWidth, height),
    );
    chartRef.current = chart;

    const ro = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width ?? container.clientWidth;
      chart.applyOptions({ width: Math.max(0, Math.floor(width)) });
    });
    ro.observe(container);
    setReady(true);

    return () => {
      ro.disconnect();
      chart.remove(); // v5 teardown: releases the canvas + all listeners
      chartRef.current = null;
      setReady(false);
    };
    // Height/options are applied in the effect below to avoid recreating the
    // chart (which would reset zoom); create-once is intentional here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Run the caller's series wiring once the chart exists and whenever `draw`
  // changes (i.e. when the underlying data changes). Cleanup removes old series.
  useEffect(() => {
    const chart = chartRef.current;
    if (!ready || !chart) return;
    const cleanup = draw(chart);
    return () => {
      // On unmount the create-chart effect's cleanup may have already run
      // `chart.remove()` (which disposes every series), so only run the
      // per-draw teardown while the chart is still alive. On a data-driven
      // re-draw the chart persists and this removes the stale series.
      if (cleanup && chartRef.current) cleanup();
    };
  }, [ready, draw]);

  // Apply size / option changes without tearing the chart down.
  useEffect(() => {
    chartRef.current?.applyOptions({ height, ...(options ?? {}) });
  }, [height, options]);

  return (
    <div
      ref={containerRef}
      className={cn("w-full", className)}
      style={{ height }}
    />
  );
}

/**
 * Height-preserving placeholder for empty / no-data states. Reuses the theme
 * tokens so it reads as part of the same system as the charts.
 */
export function ChartPlaceholder({
  height = DEFAULT_HEIGHT,
  className,
  label = "No data to display",
}: {
  height?: number;
  className?: string;
  label?: string;
}) {
  return (
    <div
      className={cn(
        "flex w-full items-center justify-center rounded-xl border border-dashed",
        className,
      )}
      style={{ height, borderColor: chartTokens.border, color: chartTokens.text }}
    >
      <span className="text-sm">{label}</span>
    </div>
  );
}

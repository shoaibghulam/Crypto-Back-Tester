"use client";

// Categorical bar chart (monthly returns, win/loss distribution, …) using
// Recharts — the right tool for aggregate/categorical data per §4.2. Positive
// bars use the profit token, negative bars use the loss token. Recharts'
// ResponsiveContainer handles its own resizing, so no ChartContainer here.

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { chartTokens } from "@/utils/tokens";
import { ChartPlaceholder } from "./ChartContainer";
import { withAlpha } from "./types";

export interface PerformanceBarChartProps {
  data: { label: string; value: number }[];
  height?: number;
  className?: string;
}

const AXIS_TICK = { fill: chartTokens.text, fontSize: 12 };

export default function PerformanceBarChart({
  data,
  height = 240,
  className,
}: PerformanceBarChartProps) {
  if (!data || data.length === 0) {
    return (
      <ChartPlaceholder height={height} className={className} label="No data" />
    );
  }

  return (
    <div className={className} style={{ width: "100%", height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: 4, left: 4 }}>
          <CartesianGrid
            stroke={chartTokens.grid}
            strokeDasharray="3 3"
            vertical={false}
          />
          <XAxis
            dataKey="label"
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={{ stroke: chartTokens.border }}
          />
          <YAxis
            tick={AXIS_TICK}
            tickLine={false}
            axisLine={false}
            width={44}
          />
          <Tooltip
            cursor={{ fill: withAlpha(chartTokens.text, 8) }}
            contentStyle={{
              background: "var(--bg-elevated)",
              border: `1px solid ${chartTokens.border}`,
              borderRadius: 8,
              color: "var(--text-primary)",
            }}
            labelStyle={{ color: chartTokens.text }}
          />
          <Bar dataKey="value" radius={[4, 4, 0, 0]}>
            {data.map((d, i) => (
              <Cell
                key={`${d.label}-${i}`}
                fill={d.value >= 0 ? chartTokens.up : chartTokens.down}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

import { StatTile } from "@/components/ui/StatTile";
import { formatMetric, formatPercent, pnlTone } from "@/lib/format";
import type { ReportMetrics } from "@/types/backtest";

export function MetricsGrid({ m }: { m: ReportMetrics }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      <StatTile label="Total return" value={formatPercent(m.total_return)} tone={pnlTone(m.total_return)} />
      <StatTile label="Net profit" value={formatMetric(m.net_profit)} tone={pnlTone(m.net_profit)} />
      <StatTile label="Win rate" value={formatPercent(m.win_rate)} />
      <StatTile label="Profit factor" value={formatMetric(m.profit_factor)} />
      <StatTile label="Sharpe ratio" value={formatMetric(m.sharpe_ratio)} />
      <StatTile
        label="Max drawdown"
        value={formatPercent(m.max_drawdown)}
        tone={m.max_drawdown < 0 ? "neg" : "flat"}
      />
      <StatTile label="Avg trade" value={formatMetric(m.average_trade)} tone={pnlTone(m.average_trade)} />
      <StatTile label="# Trades" value={String(m.num_trades)} />
    </div>
  );
}

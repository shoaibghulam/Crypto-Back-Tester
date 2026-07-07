import type { Trade } from "@/types/backtest";
import { cn } from "@/utils/tokens";
import { formatDate, formatMetric, pnlTone } from "@/lib/format";

const toneClass = { pos: "text-pos", neg: "text-neg", flat: "text-muted" } as const;

export function TradeHistoryTable({ trades }: { trades: Trade[] }) {
  if (trades.length === 0) {
    return <p className="text-sm text-muted">No trades were generated.</p>;
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-xs uppercase text-subtle">
            <th className="py-2 pr-4 font-medium">Side</th>
            <th className="py-2 pr-4 font-medium">Entry</th>
            <th className="py-2 pr-4 font-medium">Exit</th>
            <th className="py-2 pr-4 text-right font-medium">Entry px</th>
            <th className="py-2 pr-4 text-right font-medium">Exit px</th>
            <th className="py-2 pr-4 text-right font-medium">P/L</th>
            <th className="py-2 pr-4 text-right font-medium">P/L %</th>
            <th className="py-2 font-medium">Reason</th>
          </tr>
        </thead>
        <tbody className="tabular">
          {trades.map((t) => (
            <tr key={t.id} className="border-b border-border/50">
              <td className="py-2 pr-4 capitalize">{t.side}</td>
              <td className="py-2 pr-4 text-muted">{formatDate(t.entry_time)}</td>
              <td className="py-2 pr-4 text-muted">{t.exit_time ? formatDate(t.exit_time) : "—"}</td>
              <td className="py-2 pr-4 text-right">{formatMetric(t.entry_price)}</td>
              <td className="py-2 pr-4 text-right">{formatMetric(t.exit_price)}</td>
              <td className={cn("py-2 pr-4 text-right", toneClass[pnlTone(t.pnl)])}>
                {formatMetric(t.pnl)}
              </td>
              <td className={cn("py-2 pr-4 text-right", toneClass[pnlTone(t.pnl_pct)])}>
                {t.pnl_pct === null ? "—" : `${t.pnl_pct.toFixed(2)}%`}
              </td>
              <td className="py-2 text-subtle">{t.exit_reason ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

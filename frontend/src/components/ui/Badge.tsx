import { cn } from "@/utils/tokens";
import type { BacktestStatus } from "@/types/backtest";

const statusTone: Record<BacktestStatus, string> = {
  queued: "bg-surface-2 text-muted",
  running: "bg-accent/20 text-accent",
  completed: "bg-pos/20 text-pos",
  failed: "bg-neg/20 text-neg",
  cancelled: "bg-surface-2 text-subtle",
};

export function StatusBadge({ status }: { status: BacktestStatus }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium capitalize",
        statusTone[status],
      )}
    >
      {status}
    </span>
  );
}

export function Badge({ children }: { children: React.ReactNode }) {
  return (
    <span className="inline-flex items-center rounded-full bg-surface-2 px-2.5 py-0.5 text-xs text-muted">
      {children}
    </span>
  );
}

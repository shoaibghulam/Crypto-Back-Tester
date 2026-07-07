"use client";

import Link from "next/link";

import { useBacktests } from "@/hooks/useBacktest";
import { Card } from "@/components/ui/Card";
import { StatusBadge } from "@/components/ui/Badge";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/States";
import { Button } from "@/components/ui/Button";
import { formatDate } from "@/lib/format";

export default function BacktestsPage() {
  const { data, isLoading, isError, refetch } = useBacktests();

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold tracking-tight">Backtests</h1>
        <Link href="/strategies">
          <Button variant="secondary">Run from a strategy</Button>
        </Link>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-16" />
          <Skeleton className="h-16" />
        </div>
      ) : isError ? (
        <ErrorState onRetry={() => refetch()} />
      ) : (data?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="No backtest runs"
          description="Pick a strategy and run it against historical data."
          action={
            <Link href="/strategies">
              <Button size="sm">Go to strategies</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid gap-3">
          {data!.items.map((b) => (
            <Card key={b.id} className="flex items-center justify-between">
              <div>
                <Link href={`/backtests/${b.id}`} className="font-medium text-fg hover:text-accent">
                  Backtest #{b.id}
                </Link>
                <div className="mt-1 text-xs text-subtle tabular">
                  {b.timeframe} · {formatDate(b.start_date)} → {formatDate(b.end_date)}
                </div>
              </div>
              <div className="flex items-center gap-3">
                <StatusBadge status={b.status} />
                <Link href={`/backtests/${b.id}`}>
                  <Button size="sm" variant="secondary">
                    Open
                  </Button>
                </Link>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

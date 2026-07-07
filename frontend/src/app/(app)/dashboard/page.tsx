"use client";

import Link from "next/link";

import { useStrategies } from "@/hooks/useStrategies";
import { useBacktests } from "@/hooks/useBacktest";
import { StatTile } from "@/components/ui/StatTile";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/Badge";
import { EmptyState, Skeleton } from "@/components/ui/States";
import { formatDate } from "@/lib/format";

export default function DashboardPage() {
  const strategies = useStrategies();
  const backtests = useBacktests();

  const runs = backtests.data?.items ?? [];
  const completed = runs.filter((r) => r.status === "completed").length;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p className="text-sm text-muted">Your strategies and recent runs.</p>
        </div>
        <Link href="/strategies/new">
          <Button>New strategy</Button>
        </Link>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatTile label="Strategies" value={String(strategies.data?.meta.total ?? 0)} />
        <StatTile label="Backtests" value={String(backtests.data?.meta.total ?? 0)} />
        <StatTile label="Completed" value={String(completed)} tone="pos" />
        <StatTile
          label="Running"
          value={String(runs.filter((r) => r.status === "running").length)}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent backtests</CardTitle>
          <Link href="/backtests" className="text-sm text-accent hover:underline">
            View all
          </Link>
        </CardHeader>

        {backtests.isLoading ? (
          <div className="space-y-2">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : runs.length === 0 ? (
          <EmptyState
            title="No backtests yet"
            description="Create a strategy, then run it against historical data."
            action={
              <Link href="/strategies/new">
                <Button size="sm">Create your first strategy</Button>
              </Link>
            }
          />
        ) : (
          <ul className="divide-y divide-border">
            {runs.slice(0, 6).map((r) => (
              <li key={r.id} className="flex items-center justify-between py-3">
                <div>
                  <Link href={`/backtests/${r.id}`} className="text-sm text-fg hover:text-accent">
                    Backtest #{r.id}
                  </Link>
                  <div className="text-xs text-subtle">{formatDate(r.created_at)}</div>
                </div>
                <StatusBadge status={r.status} />
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}

"use client";

import Link from "next/link";

import { useBacktests } from "@/hooks/useBacktest";
import { Card } from "@/components/ui/Card";
import { EmptyState, Skeleton } from "@/components/ui/States";
import { StatusBadge } from "@/components/ui/Badge";
import { formatDate } from "@/lib/format";

export default function ReportsPage() {
  const { data, isLoading } = useBacktests();
  const completed = (data?.items ?? []).filter((b) => b.status === "completed");

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Reports</h1>
      {isLoading ? (
        <Skeleton className="h-24" />
      ) : completed.length === 0 ? (
        <EmptyState title="No completed reports" description="Run a backtest to generate a report." />
      ) : (
        <div className="grid gap-3">
          {completed.map((b) => (
            <Card key={b.id} className="flex items-center justify-between">
              <div>
                <Link href={`/backtests/${b.id}`} className="font-medium text-fg hover:text-accent">
                  Backtest #{b.id} report
                </Link>
                <div className="text-xs text-subtle">{formatDate(b.finished_at ?? b.created_at)}</div>
              </div>
              <StatusBadge status={b.status} />
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

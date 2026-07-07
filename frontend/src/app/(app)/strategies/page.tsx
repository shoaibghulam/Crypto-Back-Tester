"use client";

import Link from "next/link";

import { useStrategies, useDeleteStrategy } from "@/hooks/useStrategies";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/States";
import { formatDate } from "@/lib/format";

export default function StrategiesPage() {
  const { data, isLoading, isError, refetch } = useStrategies();
  const del = useDeleteStrategy();

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold tracking-tight">Strategies</h1>
        <Link href="/strategies/new">
          <Button>New strategy</Button>
        </Link>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          <Skeleton className="h-20" />
          <Skeleton className="h-20" />
        </div>
      ) : isError ? (
        <ErrorState onRetry={() => refetch()} />
      ) : (data?.items.length ?? 0) === 0 ? (
        <EmptyState
          title="No strategies"
          description="Build your first strategy from technical indicators."
          action={
            <Link href="/strategies/new">
              <Button size="sm">New strategy</Button>
            </Link>
          }
        />
      ) : (
        <div className="grid gap-3">
          {data!.items.map((s) => (
            <Card key={s.id} className="flex items-center justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <Link
                    href={`/backtests/new?strategyId=${s.id}`}
                    className="font-medium text-fg hover:text-accent"
                  >
                    {s.name}
                  </Link>
                  <Badge>{s.status}</Badge>
                  <Badge>v{s.version}</Badge>
                </div>
                <p className="mt-1 text-sm text-muted">
                  {s.description || `${s.rules.indicators.length} indicator(s) · ${s.rules.direction}`}
                </p>
                <div className="mt-1 text-xs text-subtle">Updated {formatDate(s.updated_at)}</div>
              </div>
              <div className="flex gap-2">
                <Link href={`/backtests/new?strategyId=${s.id}`}>
                  <Button size="sm">Backtest</Button>
                </Link>
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => del.mutate(s.id)}
                  disabled={del.isPending}
                >
                  Delete
                </Button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

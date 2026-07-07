"use client";

import { use, useMemo } from "react";
import dynamic from "next/dynamic";

import { useBacktestStatus, useBacktestResults } from "@/hooks/useBacktest";
import { useCandles } from "@/hooks/useReferenceData";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { StatusBadge } from "@/components/ui/Badge";
import { Spinner, ErrorState } from "@/components/ui/States";
import { Button } from "@/components/ui/Button";
import { MetricsGrid } from "@/components/reports/MetricsGrid";
import { TradeHistoryTable } from "@/components/trades/TradeHistoryTable";
import { tradesToMarkers } from "@/components/charts";
import { reportsService } from "@/services/reports.service";

// Charts are canvas/DOM heavy → client-only, lazy-loaded (keeps them out of SSR).
const CandlestickChart = dynamic(() => import("@/components/charts/CandlestickChart"), {
  ssr: false,
  loading: () => <ChartSkeleton />,
});
const EquityCurveChart = dynamic(() => import("@/components/charts/EquityCurveChart"), {
  ssr: false,
  loading: () => <ChartSkeleton />,
});
const DrawdownChart = dynamic(() => import("@/components/charts/DrawdownChart"), {
  ssr: false,
  loading: () => <ChartSkeleton />,
});

function ChartSkeleton() {
  return <div className="h-64 animate-pulse rounded-lg bg-surface-2" />;
}

export default function BacktestDetailPage({
  params,
}: {
  params: Promise<{ backtestId: string }>;
}) {
  const { backtestId } = use(params);
  const id = Number(backtestId);

  const status = useBacktestStatus(id);
  const isDone = status.data?.status === "completed";
  const results = useBacktestResults(id, isDone);

  const bt = results.data?.backtest;
  const candles = useCandles(
    bt?.asset_id ?? null,
    bt?.timeframe ?? "1h",
    bt?.start_date ?? "",
    bt?.end_date ?? "",
  );

  const markers = useMemo(
    () => (results.data ? tradesToMarkers(results.data.trades) : []),
    [results.data],
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">Backtest #{id}</h1>
          {status.data ? <StatusBadge status={status.data.status} /> : <Spinner />}
        </div>
        {isDone ? (
          <div className="flex gap-2">
            <a href={reportsService.exportUrl(id, "csv")} target="_blank" rel="noreferrer">
              <Button variant="secondary" size="sm">
                Export CSV
              </Button>
            </a>
            <a href={reportsService.exportUrl(id, "json")} target="_blank" rel="noreferrer">
              <Button variant="secondary" size="sm">
                Export JSON
              </Button>
            </a>
          </div>
        ) : null}
      </div>

      {/* Running / queued */}
      {status.data && !isDone && status.data.status !== "failed" ? (
        <Card className="flex items-center gap-3">
          <Spinner />
          <span className="text-sm text-muted">
            Backtest is {status.data.status}… this page updates automatically.
          </span>
        </Card>
      ) : null}

      {status.data?.status === "failed" ? (
        <ErrorState message={status.data.error_message ?? "The backtest run failed."} />
      ) : null}

      {/* Results */}
      {isDone && results.data ? (
        <>
          <MetricsGrid m={results.data.metrics} />

          <Card>
            <CardHeader>
              <CardTitle>Price & trades</CardTitle>
            </CardHeader>
            {candles.isLoading ? (
              <ChartSkeleton />
            ) : (candles.data?.length ?? 0) > 0 ? (
              <CandlestickChart candles={candles.data!} markers={markers} />
            ) : (
              <p className="text-sm text-muted">No candle data cached for this range.</p>
            )}
          </Card>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Equity curve</CardTitle>
              </CardHeader>
              <EquityCurveChart data={results.data.equity_curve} />
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Drawdown</CardTitle>
              </CardHeader>
              <DrawdownChart data={results.data.equity_curve} />
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Trade history</CardTitle>
            </CardHeader>
            <TradeHistoryTable trades={results.data.trades} />
          </Card>
        </>
      ) : null}
    </div>
  );
}

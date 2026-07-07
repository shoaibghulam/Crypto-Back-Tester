"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { useStrategies } from "@/hooks/useStrategies";
import { useAssets, useAssetCoverage } from "@/hooks/useReferenceData";
import { useCreateBacktest } from "@/hooks/useBacktest";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Input, Select, Field } from "@/components/ui/Input";
import type { Timeframe } from "@/types/candle";

// ISO datetime → yyyy-mm-dd for <input type="date">.
function toDateInput(iso: string): string {
  return iso.slice(0, 10);
}

function NewBacktestForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { data: strategies } = useStrategies();
  const { data: assets } = useAssets();
  const create = useCreateBacktest();

  const [strategyId, setStrategyId] = useState<number>(Number(params.get("strategyId")) || 0);
  const [assetId, setAssetId] = useState<number>(0);
  const [timeframe, setTimeframe] = useState<Timeframe | "">("");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [capital, setCapital] = useState(10_000);

  const { data: coverage, isLoading: coverageLoading } = useAssetCoverage(assetId || null);

  // Timeframes that actually have candles for this asset.
  const availableTimeframes = useMemo(
    () => (coverage ?? []).filter((c) => c.count > 0),
    [coverage],
  );
  const selectedCoverage = availableTimeframes.find((c) => c.timeframe === timeframe);

  // When coverage loads (or asset changes), pick the first available timeframe.
  useEffect(() => {
    if (availableTimeframes.length === 0) {
      setTimeframe("");
      return;
    }
    if (!availableTimeframes.some((c) => c.timeframe === timeframe)) {
      setTimeframe(availableTimeframes[0].timeframe);
    }
  }, [availableTimeframes, timeframe]);

  // Snap the date range to what's covered whenever the timeframe changes.
  useEffect(() => {
    if (selectedCoverage) {
      setStart(toDateInput(selectedCoverage.start));
      setEnd(toDateInput(selectedCoverage.end));
    }
  }, [selectedCoverage]);

  const noData = assetId > 0 && !coverageLoading && availableTimeframes.length === 0;

  function submit() {
    if (!selectedCoverage) return;
    create.mutate(
      {
        strategy_id: strategyId,
        asset_id: assetId,
        timeframe: selectedCoverage.timeframe,
        start_date: new Date(start).toISOString(),
        end_date: new Date(end).toISOString(),
        initial_capital: capital,
      },
      { onSuccess: (bt) => router.push(`/backtests/${bt.id}`) },
    );
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">New backtest</h1>
      <Card>
        <CardHeader>
          <CardTitle>Configuration</CardTitle>
        </CardHeader>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Strategy">
            <Select value={strategyId} onChange={(e) => setStrategyId(Number(e.target.value))}>
              <option value={0}>Select…</option>
              {strategies?.items.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Asset">
            <Select value={assetId} onChange={(e) => setAssetId(Number(e.target.value))}>
              <option value={0}>Select…</option>
              {assets?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.symbol} ({a.exchange})
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Timeframe">
            <Select
              value={timeframe}
              onChange={(e) => setTimeframe(e.target.value as Timeframe)}
              disabled={!assetId || availableTimeframes.length === 0}
            >
              {availableTimeframes.length === 0 ? (
                <option value="">{assetId ? "No data" : "Select an asset first"}</option>
              ) : (
                availableTimeframes.map((c) => (
                  <option key={c.timeframe} value={c.timeframe}>
                    {c.timeframe} ({c.count.toLocaleString()} candles)
                  </option>
                ))
              )}
            </Select>
          </Field>
          <Field label="Initial capital (USD)">
            <Input type="number" value={capital} onChange={(e) => setCapital(Number(e.target.value))} />
          </Field>
          <Field label="Start date">
            <Input
              type="date"
              value={start}
              min={selectedCoverage ? toDateInput(selectedCoverage.start) : undefined}
              max={end || (selectedCoverage ? toDateInput(selectedCoverage.end) : undefined)}
              onChange={(e) => setStart(e.target.value)}
              disabled={!selectedCoverage}
            />
          </Field>
          <Field label="End date">
            <Input
              type="date"
              value={end}
              min={start || (selectedCoverage ? toDateInput(selectedCoverage.start) : undefined)}
              max={selectedCoverage ? toDateInput(selectedCoverage.end) : undefined}
              onChange={(e) => setEnd(e.target.value)}
              disabled={!selectedCoverage}
            />
          </Field>
        </div>

        {selectedCoverage ? (
          <p className="mt-4 text-xs text-subtle">
            Data available for {selectedCoverage.timeframe}: {toDateInput(selectedCoverage.start)} →{" "}
            {toDateInput(selectedCoverage.end)} ({selectedCoverage.count.toLocaleString()} candles).
          </p>
        ) : null}

        {noData ? (
          <p className="mt-4 text-sm text-warn">
            No candle data has been ingested for this asset yet. Pick another asset, or run the
            backfill (<span className="tabular">scripts.ingest</span>) for it.
          </p>
        ) : null}

        {create.isError ? (
          <p className="mt-4 text-sm text-neg">Could not start backtest. Check your selections.</p>
        ) : null}

        <div className="mt-6 flex justify-end gap-3">
          <Button variant="secondary" onClick={() => router.back()}>
            Cancel
          </Button>
          <Button
            onClick={submit}
            disabled={!strategyId || !selectedCoverage || !start || !end || create.isPending}
          >
            {create.isPending ? "Starting…" : "Run backtest"}
          </Button>
        </div>
      </Card>
    </div>
  );
}

export default function NewBacktestPage() {
  return (
    <Suspense fallback={null}>
      <NewBacktestForm />
    </Suspense>
  );
}

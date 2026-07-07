"use client";

import { useState } from "react";
import dynamic from "next/dynamic";

import { useAssets, useCandles } from "@/hooks/useReferenceData";
import { Card, CardHeader, CardTitle } from "@/components/ui/Card";
import { Select } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/States";
import type { Timeframe } from "@/types/candle";

const CandlestickChart = dynamic(() => import("@/components/charts/CandlestickChart"), {
  ssr: false,
  loading: () => <div className="h-96 animate-pulse rounded-lg bg-surface-2" />,
});

const TIMEFRAMES: Timeframe[] = ["1m", "5m", "15m", "1h", "4h", "1d"];

export default function ChartsPage() {
  const { data: assets } = useAssets();
  const [assetId, setAssetId] = useState<number>(0);
  const [timeframe, setTimeframe] = useState<Timeframe>("1h");

  const candles = useCandles(assetId || null, timeframe, "2024-01-01", "2024-06-01");

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Market explorer</h1>
      <Card>
        <CardHeader>
          <CardTitle>Candlesticks</CardTitle>
          <div className="flex gap-2">
            <Select className="w-44" value={assetId} onChange={(e) => setAssetId(Number(e.target.value))}>
              <option value={0}>Select asset…</option>
              {assets?.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.symbol}
                </option>
              ))}
            </Select>
            <Select className="w-24" value={timeframe} onChange={(e) => setTimeframe(e.target.value as Timeframe)}>
              {TIMEFRAMES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </Select>
          </div>
        </CardHeader>
        {!assetId ? (
          <p className="text-sm text-muted">Choose an asset to load candles.</p>
        ) : candles.isLoading ? (
          <Skeleton className="h-96" />
        ) : (candles.data?.length ?? 0) > 0 ? (
          <CandlestickChart candles={candles.data!} height={400} />
        ) : (
          <p className="text-sm text-muted">No candles cached — ingest data for this asset first.</p>
        )}
      </Card>
    </div>
  );
}

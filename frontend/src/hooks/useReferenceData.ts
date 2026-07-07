"use client";

import { useQuery } from "@tanstack/react-query";

import { assetsService } from "@/services/assets.service";
import { indicatorsService } from "@/services/indicators.service";
import { queryKeys } from "@/services/queryKeys";
import type { Timeframe } from "@/types/candle";

export function useAssets() {
  return useQuery({
    queryKey: queryKeys.assets.all,
    queryFn: () => assetsService.list(),
    staleTime: 5 * 60_000,
  });
}

export function useAssetCoverage(assetId: number | null) {
  return useQuery({
    queryKey: ["assets", assetId ?? -1, "coverage"],
    queryFn: () => assetsService.coverage(assetId as number),
    enabled: assetId !== null && assetId > 0,
  });
}

export function useIndicators() {
  return useQuery({
    queryKey: queryKeys.indicators,
    queryFn: () => indicatorsService.list(),
    staleTime: 60 * 60_000, // catalog is effectively static
  });
}

export function useCandles(
  assetId: number | null,
  timeframe: Timeframe,
  start: string,
  end: string,
) {
  return useQuery({
    queryKey: queryKeys.assets.candles(assetId ?? -1, timeframe, start, end),
    queryFn: () => assetsService.candles(assetId as number, timeframe, start, end),
    enabled: assetId !== null && Boolean(start) && Boolean(end),
  });
}

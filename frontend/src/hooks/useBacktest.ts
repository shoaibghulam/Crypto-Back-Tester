"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { backtestsService } from "@/services/backtests.service";
import { queryKeys } from "@/services/queryKeys";
import type { BacktestCreate, BacktestStatus } from "@/types/backtest";

const TERMINAL: BacktestStatus[] = ["completed", "failed", "cancelled"];

export function useBacktests(page = 1) {
  return useQuery({
    queryKey: queryKeys.backtests.list(page),
    queryFn: () => backtestsService.list(page),
  });
}

export function useCreateBacktest() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: BacktestCreate) => backtestsService.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.backtests.all }),
  });
}

/** Polls status every 2s until the run reaches a terminal state (docs/03 §5). */
export function useBacktestStatus(id: number | null) {
  return useQuery({
    queryKey: queryKeys.backtests.status(id ?? -1),
    queryFn: () => backtestsService.status(id as number),
    enabled: id !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status && TERMINAL.includes(status) ? false : 2000;
    },
  });
}

export function useBacktestResults(id: number | null, enabled: boolean) {
  return useQuery({
    queryKey: queryKeys.backtests.results(id ?? -1),
    queryFn: () => backtestsService.results(id as number),
    enabled: id !== null && enabled,
  });
}

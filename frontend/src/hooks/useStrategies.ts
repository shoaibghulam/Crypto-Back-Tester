"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { strategiesService } from "@/services/strategies.service";
import { queryKeys } from "@/services/queryKeys";
import type { StrategyCreate, StrategyUpdate } from "@/types/strategy";

export function useStrategies(page = 1) {
  return useQuery({
    queryKey: queryKeys.strategies.list(page),
    queryFn: () => strategiesService.list(page),
  });
}

export function useStrategy(id: number | null) {
  return useQuery({
    queryKey: queryKeys.strategies.detail(id ?? -1),
    queryFn: () => strategiesService.get(id as number),
    enabled: id !== null,
  });
}

export function useCreateStrategy() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: StrategyCreate) => strategiesService.create(payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.strategies.all }),
  });
}

export function useUpdateStrategy(id: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (payload: StrategyUpdate) => strategiesService.update(id, payload),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.strategies.all }),
  });
}

export function useDeleteStrategy() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => strategiesService.remove(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: queryKeys.strategies.all }),
  });
}

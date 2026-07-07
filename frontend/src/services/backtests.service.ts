import type { ApiResponse, Paginated } from "@/types/api";
import type {
  Backtest,
  BacktestCreate,
  BacktestResult,
  BacktestStatusInfo,
} from "@/types/backtest";
import { apiClient, unwrap } from "./apiClient";

export const backtestsService = {
  async list(page = 1, limit = 20): Promise<Paginated<Backtest>> {
    const res = await apiClient.get<ApiResponse<Backtest[]>>("/backtests", {
      params: { page, limit },
    });
    return {
      items: unwrap(res),
      meta: res.data.meta?.pagination ?? { total: 0, page, limit, pages: 0 },
    };
  },

  async create(payload: BacktestCreate): Promise<Backtest> {
    const res = await apiClient.post<ApiResponse<Backtest>>("/backtests", payload);
    return unwrap(res);
  },

  async get(id: number): Promise<Backtest> {
    const res = await apiClient.get<ApiResponse<Backtest>>(`/backtests/${id}`);
    return unwrap(res);
  },

  async status(id: number): Promise<BacktestStatusInfo> {
    const res = await apiClient.get<ApiResponse<BacktestStatusInfo>>(`/backtests/${id}/status`);
    return unwrap(res);
  },

  async results(id: number): Promise<BacktestResult> {
    const res = await apiClient.get<ApiResponse<BacktestResult>>(`/backtests/${id}/results`);
    return unwrap(res);
  },
};

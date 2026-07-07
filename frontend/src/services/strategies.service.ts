import type { ApiResponse, Paginated } from "@/types/api";
import type { Strategy, StrategyCreate, StrategyUpdate } from "@/types/strategy";
import { apiClient, unwrap } from "./apiClient";

export const strategiesService = {
  async list(page = 1, limit = 20): Promise<Paginated<Strategy>> {
    const res = await apiClient.get<ApiResponse<Strategy[]>>("/strategies", {
      params: { page, limit },
    });
    return {
      items: unwrap(res),
      meta: res.data.meta?.pagination ?? { total: 0, page, limit, pages: 0 },
    };
  },

  async get(id: number): Promise<Strategy> {
    const res = await apiClient.get<ApiResponse<Strategy>>(`/strategies/${id}`);
    return unwrap(res);
  },

  async create(payload: StrategyCreate): Promise<Strategy> {
    const res = await apiClient.post<ApiResponse<Strategy>>("/strategies", payload);
    return unwrap(res);
  },

  async update(id: number, payload: StrategyUpdate): Promise<Strategy> {
    const res = await apiClient.patch<ApiResponse<Strategy>>(`/strategies/${id}`, payload);
    return unwrap(res);
  },

  async remove(id: number): Promise<void> {
    await apiClient.delete(`/strategies/${id}`);
  },
};

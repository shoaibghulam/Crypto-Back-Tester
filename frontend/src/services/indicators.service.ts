import type { ApiResponse } from "@/types/api";
import type { Indicator } from "@/types/indicator";
import { apiClient, unwrap } from "./apiClient";

export const indicatorsService = {
  async list(): Promise<Indicator[]> {
    const res = await apiClient.get<ApiResponse<Indicator[]>>("/indicators");
    return unwrap(res);
  },
};

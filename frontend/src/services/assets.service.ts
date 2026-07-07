import type { ApiResponse } from "@/types/api";
import type { Asset, Candle, Timeframe, TimeframeCoverage } from "@/types/candle";
import { apiClient, unwrap } from "./apiClient";

export const assetsService = {
  async list(): Promise<Asset[]> {
    const res = await apiClient.get<ApiResponse<Asset[]>>("/assets");
    return unwrap(res);
  },

  async coverage(assetId: number): Promise<TimeframeCoverage[]> {
    const res = await apiClient.get<ApiResponse<TimeframeCoverage[]>>(
      `/assets/${assetId}/coverage`,
    );
    return unwrap(res);
  },

  async timeframes(): Promise<string[]> {
    const res = await apiClient.get<ApiResponse<string[]>>("/assets/timeframes");
    return unwrap(res);
  },

  async candles(
    assetId: number,
    timeframe: Timeframe,
    start: string,
    end: string,
  ): Promise<Candle[]> {
    const res = await apiClient.get<ApiResponse<Candle[]>>(`/assets/${assetId}/candles`, {
      params: { timeframe, start, end },
    });
    return unwrap(res);
  },
};

import type { ApiResponse } from "@/types/api";
import type { EquityPoint, ReportMetrics } from "@/types/backtest";
import { apiClient, unwrap } from "./apiClient";
import { env } from "@/config/env";

interface ReportPayload {
  metrics: ReportMetrics;
  equity_curve: EquityPoint[];
}

export const reportsService = {
  async get(backtestId: number): Promise<ReportPayload> {
    const res = await apiClient.get<ApiResponse<ReportPayload>>(`/reports/${backtestId}`);
    return unwrap(res);
  },

  /** Absolute URL for a report export (opened/downloaded directly). */
  exportUrl(backtestId: number, format: "json" | "csv"): string {
    return `${env.apiUrl}/reports/${backtestId}/export?format=${format}`;
  },
};

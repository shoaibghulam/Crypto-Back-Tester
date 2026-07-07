// Centralized query-key factory (docs/03 §5) — one source of truth for cache
// keys so invalidation stays consistent.

export const queryKeys = {
  me: ["me"] as const,
  strategies: {
    all: ["strategies"] as const,
    list: (page: number) => ["strategies", "list", page] as const,
    detail: (id: number) => ["strategies", "detail", id] as const,
  },
  backtests: {
    all: ["backtests"] as const,
    list: (page: number) => ["backtests", "list", page] as const,
    detail: (id: number) => ["backtests", "detail", id] as const,
    status: (id: number) => ["backtests", "status", id] as const,
    results: (id: number) => ["backtests", "results", id] as const,
  },
  reports: {
    detail: (backtestId: number) => ["reports", backtestId] as const,
  },
  assets: {
    all: ["assets"] as const,
    candles: (assetId: number, timeframe: string, start: string, end: string) =>
      ["assets", assetId, "candles", timeframe, start, end] as const,
  },
  indicators: ["indicators"] as const,
};

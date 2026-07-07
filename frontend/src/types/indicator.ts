export type IndicatorCategory = "trend" | "momentum" | "volatility" | "volume";

// Catalog entry from GET /api/v1/indicators (mirrors backend IndicatorRead).
export interface Indicator {
  slug: string;
  name: string;
  category: IndicatorCategory;
  default_params: Record<string, unknown>;
  description?: string | null;
}

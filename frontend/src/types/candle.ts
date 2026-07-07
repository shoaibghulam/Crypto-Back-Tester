export type Timeframe = "1m" | "5m" | "15m" | "1h" | "4h" | "1d";
export type Exchange = "binance" | "bybit" | "okx";

export interface Candle {
  open_time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface Asset {
  id: number;
  symbol: string;
  base_asset: string;
  quote_asset: string;
  exchange: Exchange;
  is_active: boolean;
  created_at: string;
}

export interface TimeframeCoverage {
  timeframe: Timeframe;
  start: string;
  end: string;
  count: number;
}

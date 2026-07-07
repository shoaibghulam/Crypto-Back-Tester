import type { Timeframe } from "./candle";

export type BacktestStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export interface BacktestConfig {
  taker_fee_rate?: number | null;
  slippage_pct?: number | null;
}

export interface BacktestCreate {
  strategy_id: number;
  asset_id: number;
  timeframe: Timeframe;
  start_date: string;
  end_date: string;
  initial_capital: number;
  config?: BacktestConfig;
}

export interface Backtest {
  id: number;
  user_id: number;
  strategy_id: number;
  asset_id: number;
  timeframe: Timeframe;
  start_date: string;
  end_date: string;
  initial_capital: number;
  status: BacktestStatus;
  error_message: string | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface BacktestStatusInfo {
  id: number;
  status: BacktestStatus;
  error_message: string | null;
}

export interface Trade {
  id: number;
  side: "long" | "short";
  entry_time: string;
  entry_price: number;
  exit_time: string | null;
  exit_price: number | null;
  quantity: number;
  fees: number;
  slippage: number;
  pnl: number | null;
  pnl_pct: number | null;
  exit_reason: string | null;
  bar_index: number | null;
}

export interface EquityPoint {
  time: string;
  equity: number;
}

export interface BacktestResult {
  backtest: Backtest;
  metrics: ReportMetrics;
  equity_curve: EquityPoint[];
  trades: Trade[];
}

export interface ReportMetrics {
  total_return: number;
  net_profit: number;
  win_rate: number;
  loss_rate: number;
  sharpe_ratio: number | null;
  profit_factor: number | null;
  max_drawdown: number;
  average_trade: number;
  num_trades: number;
  no_trades?: boolean;
}

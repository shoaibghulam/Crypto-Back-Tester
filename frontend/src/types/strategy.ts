// Strategy JSON DSL — mirrors backend app/schemas/strategy.py and docs/04 §4.

export type StrategyStatus = "draft" | "active" | "archived";
export type Direction = "long_only" | "short_only" | "long_short";
export type ComparisonOp =
  | "<"
  | ">"
  | "<="
  | ">="
  | "crosses_above"
  | "crosses_below";
export type LogicalOp = "and" | "or";
export type PriceField = "open" | "high" | "low" | "close" | "volume";

export type Operand =
  | { type: "indicator"; ref: string }
  | { type: "price"; field: PriceField }
  | { type: "value"; value: number };

export interface ComparisonNode {
  left: Operand;
  op: ComparisonOp;
  right: Operand;
}

export interface LogicalNode {
  op: LogicalOp;
  conditions: ConditionNode[];
}

export type ConditionNode = LogicalNode | ComparisonNode;

export interface IndicatorInstance {
  id: string; // registry slug (rsi, ema, ...)
  instance: string; // unique ref name, e.g. "rsi_14"
  params: Record<string, unknown>;
}

export interface PositionSizing {
  type: "percent_equity" | "fixed_fractional" | "fixed_amount";
  value: number;
}

export interface RiskConfig {
  position_sizing: PositionSizing;
  stop_loss_pct?: number | null;
  take_profit_pct?: number | null;
}

export interface StrategyRules {
  direction: Direction;
  indicators: IndicatorInstance[];
  entry: ConditionNode;
  exit: ConditionNode;
  risk: RiskConfig;
}

export interface Strategy {
  id: number;
  user_id: number;
  name: string;
  description: string | null;
  rules: StrategyRules;
  status: StrategyStatus;
  version: number;
  is_public: boolean;
  created_at: string;
  updated_at: string;
}

export interface StrategyCreate {
  name: string;
  description?: string | null;
  rules: StrategyRules;
}

export type StrategyUpdate = Partial<{
  name: string;
  description: string | null;
  rules: StrategyRules;
  status: StrategyStatus;
  is_public: boolean;
}>;

// Type guard used by the rule renderer.
export function isLogicalNode(node: ConditionNode): node is LogicalNode {
  return (node as LogicalNode).op === "and" || (node as LogicalNode).op === "or";
}

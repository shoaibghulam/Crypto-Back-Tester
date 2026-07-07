"""Strategy schemas including Pydantic models for the JSON DSL (docs/04 §4).

Structural validation happens here (well-formed operands/operators/tree). Deeper
semantic validation — that every indicator `ref` matches a declared instance —
is done by `engine.validate_strategy` in the service layer.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import StrategyStatus

# ── DSL: operands ─────────────────────────────────────────────────────────────
class IndicatorOperand(BaseModel):
    type: Literal["indicator"]
    ref: str  # e.g. "rsi_14.rsi"


class PriceOperand(BaseModel):
    type: Literal["price"]
    field: Literal["open", "high", "low", "close", "volume"]


class ValueOperand(BaseModel):
    type: Literal["value"]
    value: float


Operand = Annotated[
    Union[IndicatorOperand, PriceOperand, ValueOperand],
    Field(discriminator="type"),
]

ComparisonOp = Literal["<", ">", "<=", ">=", "crosses_above", "crosses_below"]


# ── DSL: condition tree ───────────────────────────────────────────────────────
class ComparisonNode(BaseModel):
    left: Operand
    op: ComparisonOp
    right: Operand


class LogicalNode(BaseModel):
    op: Literal["and", "or"]
    conditions: list["ConditionNode"] = Field(min_length=1)


ConditionNode = Union[LogicalNode, ComparisonNode]


# ── DSL: indicators & risk ────────────────────────────────────────────────────
class IndicatorInstance(BaseModel):
    id: str  # registry slug: sma|ema|rsi|macd|bbands|atr|vwap|stoch_rsi
    instance: str  # unique name used in refs, e.g. "rsi_14"
    params: dict[str, Any] = Field(default_factory=dict)


class PositionSizing(BaseModel):
    type: Literal["percent_equity", "fixed_fractional", "fixed_amount"] = "percent_equity"
    value: float = 100.0


class RiskConfig(BaseModel):
    position_sizing: PositionSizing = Field(default_factory=PositionSizing)
    stop_loss_pct: float | None = Field(default=None, ge=0)
    take_profit_pct: float | None = Field(default=None, ge=0)


class StrategyRules(BaseModel):
    """The DSL document stored in strategies.rules and consumed by the engine."""

    model_config = ConfigDict(extra="forbid")

    direction: Literal["long_only", "short_only", "long_short"] = "long_only"
    indicators: list[IndicatorInstance] = Field(default_factory=list)
    entry: ConditionNode
    exit: ConditionNode
    risk: RiskConfig = Field(default_factory=RiskConfig)


# ── CRUD schemas ──────────────────────────────────────────────────────────────
class StrategyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    rules: StrategyRules


class StrategyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    rules: StrategyRules | None = None
    status: StrategyStatus | None = None
    is_public: bool | None = None


class StrategyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    name: str
    description: str | None
    rules: dict[str, Any]
    status: StrategyStatus
    version: int
    is_public: bool
    created_at: datetime
    updated_at: datetime


LogicalNode.model_rebuild()

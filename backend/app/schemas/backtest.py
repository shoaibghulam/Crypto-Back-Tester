from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import BacktestStatus, Timeframe


class BacktestConfig(BaseModel):
    """Optional execution overrides; defaults come from settings."""

    taker_fee_rate: float | None = Field(default=None, ge=0, le=0.1)
    slippage_pct: float | None = Field(default=None, ge=0, le=0.1)


class BacktestCreate(BaseModel):
    strategy_id: int
    asset_id: int
    timeframe: Timeframe
    start_date: datetime
    end_date: datetime
    initial_capital: float = Field(default=10_000.0, gt=0)
    config: BacktestConfig = Field(default_factory=BacktestConfig)


class BacktestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    strategy_id: int
    asset_id: int
    timeframe: Timeframe
    start_date: datetime
    end_date: datetime
    initial_capital: float
    status: BacktestStatus
    error_message: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class BacktestStatusRead(BaseModel):
    """Lightweight polling payload."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    status: BacktestStatus
    error_message: str | None


class TradeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    side: str
    entry_time: datetime
    entry_price: float
    exit_time: datetime | None
    exit_price: float | None
    quantity: float
    fees: float
    slippage: float
    pnl: float | None
    pnl_pct: float | None
    exit_reason: str | None
    bar_index: int | None


class BacktestResultRead(BaseModel):
    """Full results: the backtest, its metrics, equity curve and trades."""

    backtest: BacktestRead
    metrics: dict[str, Any]
    equity_curve: list[dict[str, Any]]
    trades: list[TradeRead]

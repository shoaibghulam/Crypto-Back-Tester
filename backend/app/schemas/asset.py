from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.enums import Exchange, Timeframe


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    base_asset: str
    quote_asset: str
    exchange: Exchange
    is_active: bool
    created_at: datetime


class CandleRead(BaseModel):
    open_time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


class TimeframeCoverage(BaseModel):
    """What candle data exists for an asset — drives the backtest form's
    available timeframes and date bounds so users can't pick empty ranges."""

    timeframe: Timeframe
    start: datetime
    end: datetime
    count: int


# Static list of supported timeframes for the /assets/timeframes helper endpoint.
SUPPORTED_TIMEFRAMES: list[str] = [tf.value for tf in Timeframe]

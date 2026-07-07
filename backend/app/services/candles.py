"""Load OHLCV candles from the DB into the DataFrame shape the engine expects.

Hot path: a single indexed range scan on the composite PK
(asset_id, timeframe, open_time).
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import Timeframe
from app.models.historical_price import HistoricalPrice

CANDLE_COLUMNS = ["open_time", "open", "high", "low", "close", "volume"]


async def load_candles(
    db: AsyncSession,
    *,
    asset_id: int,
    timeframe: Timeframe,
    start: datetime,
    end: datetime,
) -> pd.DataFrame:
    stmt = (
        select(
            HistoricalPrice.open_time,
            HistoricalPrice.open,
            HistoricalPrice.high,
            HistoricalPrice.low,
            HistoricalPrice.close,
            HistoricalPrice.volume,
        )
        .where(
            HistoricalPrice.asset_id == asset_id,
            HistoricalPrice.timeframe == timeframe,
            HistoricalPrice.open_time >= start,
            HistoricalPrice.open_time <= end,
        )
        .order_by(HistoricalPrice.open_time.asc())
    )
    rows = (await db.execute(stmt)).all()
    df = pd.DataFrame(rows, columns=CANDLE_COLUMNS)
    if not df.empty:
        for col in ("open", "high", "low", "close", "volume"):
            df[col] = df[col].astype(float)
        df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
    return df

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbDep
from app.models.asset import Asset
from app.models.enums import Timeframe
from app.models.historical_price import HistoricalPrice
from app.schemas.asset import (
    SUPPORTED_TIMEFRAMES,
    AssetRead,
    CandleRead,
    TimeframeCoverage,
)
from app.schemas.common import Envelope, ok
from app.services.candles import load_candles

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("", response_model=Envelope[list[AssetRead]])
async def list_assets(db: DbDep, user: CurrentUser) -> Envelope[list[AssetRead]]:
    result = await db.execute(select(Asset).where(Asset.is_active.is_(True)))
    return ok([AssetRead.model_validate(a) for a in result.scalars().all()])


@router.get("/timeframes", response_model=Envelope[list[str]])
async def list_timeframes(user: CurrentUser) -> Envelope[list[str]]:
    return ok(SUPPORTED_TIMEFRAMES)


@router.get("/{asset_id}/coverage", response_model=Envelope[list[TimeframeCoverage]])
async def get_coverage(
    db: DbDep, user: CurrentUser, asset_id: int
) -> Envelope[list[TimeframeCoverage]]:
    """Per-timeframe candle coverage (min/max time + count) for an asset."""
    rows = (
        await db.execute(
            select(
                HistoricalPrice.timeframe,
                func.min(HistoricalPrice.open_time),
                func.max(HistoricalPrice.open_time),
                func.count(),
            )
            .where(HistoricalPrice.asset_id == asset_id)
            .group_by(HistoricalPrice.timeframe)
        )
    ).all()
    coverage = [
        TimeframeCoverage(timeframe=r[0], start=r[1], end=r[2], count=r[3]) for r in rows
    ]
    return ok(coverage)


@router.get("/{asset_id}/candles", response_model=Envelope[list[CandleRead]])
async def get_candles(
    db: DbDep,
    user: CurrentUser,
    asset_id: int,
    timeframe: Timeframe,
    start: datetime = Query(...),
    end: datetime = Query(...),
) -> Envelope[list[CandleRead]]:
    df = await load_candles(db, asset_id=asset_id, timeframe=timeframe, start=start, end=end)
    candles = [
        CandleRead(
            open_time=row.open_time,
            open=row.open,
            high=row.high,
            low=row.low,
            close=row.close,
            volume=row.volume,
        )
        for row in df.itertuples(index=False)
    ]
    return ok(candles)

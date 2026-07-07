"""Market-data ingestion via ccxt (docs/05 §7).

Unified async `fetch_ohlcv` across Binance/Bybit/OKX, paginated backfill with
idempotent upsert on the composite PK so re-runs never duplicate candles.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.asset import Asset
from app.models.enums import Exchange, Timeframe
from app.models.historical_price import HistoricalPrice

# ccxt uses these exact timeframe strings; our enum values already match.
_EXCHANGE_MAX_LIMIT = 1000


def _timeframe_ms(tf: Timeframe) -> int:
    minutes = {
        Timeframe.M1: 1,
        Timeframe.M5: 5,
        Timeframe.M15: 15,
        Timeframe.H1: 60,
        Timeframe.H4: 240,
        Timeframe.D1: 1440,
    }[tf]
    return minutes * 60_000


async def backfill_asset(
    db: AsyncSession,
    *,
    asset: Asset,
    timeframe: Timeframe,
    since: datetime,
    until: datetime | None = None,
) -> int:
    """Fetch and upsert candles for one asset+timeframe. Returns rows written.

    Uses ccxt's async support; enableRateLimit lets ccxt self-throttle.
    """
    import aiohttp
    import ccxt.async_support as ccxt  # local import: keeps ccxt out of hot import path

    exchange_cls = getattr(ccxt, asset.exchange.value)
    client = exchange_cls({"enableRateLimit": True})
    # Force aiohttp's ThreadedResolver (system DNS). When the optional `aiodns`
    # package is installed, aiohttp defaults to its c-ares resolver, which fails
    # with "Could not contact DNS servers" on some Windows setups. The threaded
    # resolver uses socket.getaddrinfo and works everywhere.
    client.session = aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(resolver=aiohttp.ThreadedResolver())
    )
    written = 0
    cursor = int(since.timestamp() * 1000)
    end_ms = int((until or datetime.now(UTC)).timestamp() * 1000)
    step = _timeframe_ms(timeframe)

    try:
        while cursor < end_ms:
            batch = await client.fetch_ohlcv(
                asset.symbol, timeframe=timeframe.value, since=cursor, limit=_EXCHANGE_MAX_LIMIT
            )
            if not batch:
                break
            written += await _upsert_candles(db, asset.id, timeframe, batch)
            cursor = batch[-1][0] + step
            if len(batch) < _EXCHANGE_MAX_LIMIT:
                break
        await db.commit()
    finally:
        await client.close()
    return written


async def _upsert_candles(
    db: AsyncSession, asset_id: int, timeframe: Timeframe, batch: list[list]
) -> int:
    rows = [
        {
            "asset_id": asset_id,
            "timeframe": timeframe,
            "open_time": datetime.fromtimestamp(c[0] / 1000, tz=UTC),
            "open": c[1],
            "high": c[2],
            "low": c[3],
            "close": c[4],
            "volume": c[5],
        }
        for c in batch
        if _valid_candle(c)
    ]
    if not rows:
        return 0
    # SQLite upsert; for PostgreSQL swap in postgresql.insert with the same
    # index_elements (documented in docs/05 §7 — kept dialect-simple for MVP).
    stmt = sqlite_insert(HistoricalPrice).values(rows)
    stmt = stmt.on_conflict_do_nothing(
        index_elements=["asset_id", "timeframe", "open_time"]
    )
    await db.execute(stmt)
    return len(rows)


def _valid_candle(c: list) -> bool:
    # OHLC sanity: high >= low, positive prices.
    return len(c) >= 6 and c[2] >= c[3] and c[3] > 0


async def get_asset(db: AsyncSession, exchange: Exchange, symbol: str) -> Asset | None:
    return await db.scalar(
        select(Asset).where(Asset.exchange == exchange, Asset.symbol == symbol)
    )

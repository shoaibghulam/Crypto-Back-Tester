"""DEV-ONLY synthetic OHLCV seeder.

For local demos when live exchange APIs are unreachable (geo-blocks, offline).
Generates a deterministic oscillating price series so indicator strategies
(e.g. RSI mean-reversion) actually trigger trades. NOT real market data.

Usage:  python -m scripts.seed_candles [asset_id] [bars]
"""

from __future__ import annotations

import asyncio
import math
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete

from app.database.session import async_session_factory, create_all_dev
from app.models.enums import Timeframe
from app.models.historical_price import HistoricalPrice


async def main() -> None:
    asset_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    bars = int(sys.argv[2]) if len(sys.argv) > 2 else 1200
    tf = Timeframe.H1
    start = datetime(2024, 1, 1, tzinfo=UTC)

    await create_all_dev()
    async with async_session_factory() as db:
        # Idempotent: clear existing synthetic range for this asset+tf first.
        await db.execute(
            delete(HistoricalPrice).where(
                HistoricalPrice.asset_id == asset_id, HistoricalPrice.timeframe == tf
            )
        )
        for i in range(bars):
            # Trend + multi-period oscillation → RSI swings through 30/70.
            base = 42000 + i * 8
            osc = 1800 * math.sin(i / 11) + 600 * math.sin(i / 3.3)
            close = base + osc
            openp = base + 1800 * math.sin((i - 1) / 11) + 600 * math.sin((i - 1) / 3.3)
            high = max(openp, close) + 120
            low = min(openp, close) - 120
            t = start + timedelta(hours=i)
            db.add(
                HistoricalPrice(
                    asset_id=asset_id,
                    timeframe=tf,
                    open_time=t,
                    open=round(openp, 2),
                    high=round(high, 2),
                    low=round(low, 2),
                    close=round(close, 2),
                    volume=round(100 + 50 * abs(math.sin(i / 5)), 4),
                    close_time=t + timedelta(hours=1),
                )
            )
        await db.commit()
        print(f"Seeded {bars} synthetic {tf} candles for asset {asset_id} "
              f"({start:%Y-%m-%d} to {start + timedelta(hours=bars):%Y-%m-%d}).")


if __name__ == "__main__":
    asyncio.run(main())

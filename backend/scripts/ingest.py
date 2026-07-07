"""One-off / cron OHLCV backfill via ccxt.

Usage:
    python -m scripts.ingest BTC/USDT 1h 2024-01-01 2024-03-01 [binance]

Backfills candles for an existing asset (must be seeded) and upserts them into
historical_prices so backtests over that range can run.
"""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime

from app.database.session import async_session_factory, create_all_dev
from app.models.enums import Exchange, Timeframe
from app.services.market_data import backfill_asset, get_asset


async def main() -> None:
    symbol = sys.argv[1] if len(sys.argv) > 1 else "BTC/USDT"
    timeframe = Timeframe(sys.argv[2]) if len(sys.argv) > 2 else Timeframe.H1
    start = datetime.fromisoformat(sys.argv[3]).replace(tzinfo=UTC) if len(sys.argv) > 3 else datetime(2024, 1, 1, tzinfo=UTC)
    end = datetime.fromisoformat(sys.argv[4]).replace(tzinfo=UTC) if len(sys.argv) > 4 else datetime(2024, 3, 1, tzinfo=UTC)
    exchange = Exchange(sys.argv[5]) if len(sys.argv) > 5 else Exchange.BINANCE

    await create_all_dev()
    async with async_session_factory() as db:
        asset = await get_asset(db, exchange, symbol)
        if asset is None:
            print(f"Asset {symbol} on {exchange} not found — run scripts.seed first.")
            return
        print(f"Backfilling {symbol} {timeframe} on {exchange} from {start} to {end}…")
        written = await backfill_asset(db, asset=asset, timeframe=timeframe, since=start, until=end)
        print(f"Upserted {written} candles.")


if __name__ == "__main__":
    asyncio.run(main())

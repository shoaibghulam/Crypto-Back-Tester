"""Seed reference data: the indicator catalog (from the engine registry) and a
handful of sample assets.

Run:  python -m scripts.seed
Idempotent — upserts by natural key, safe to run repeatedly.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select

from app.database.session import async_session_factory, create_all_dev
from app.models.asset import Asset
from app.models.enums import Exchange, IndicatorCategory
from app.models.indicator import Indicator
from app.services.engine import list_indicators

SAMPLE_ASSETS = [
    {"symbol": "BTC/USDT", "base_asset": "BTC", "quote_asset": "USDT", "exchange": Exchange.BINANCE},
    {"symbol": "ETH/USDT", "base_asset": "ETH", "quote_asset": "USDT", "exchange": Exchange.BINANCE},
    {"symbol": "SOL/USDT", "base_asset": "SOL", "quote_asset": "USDT", "exchange": Exchange.BINANCE},
]


async def seed_indicators(db) -> int:
    count = 0
    for spec in list_indicators():
        existing = await db.scalar(select(Indicator).where(Indicator.slug == spec.slug))
        # Engine category is uppercase ("TREND"); DB enum member name matches.
        category = IndicatorCategory[spec.category]
        if existing is None:
            db.add(
                Indicator(
                    slug=spec.slug,
                    name=spec.name,
                    category=category,
                    default_params=spec.default_params,
                    description=spec.description,
                )
            )
            count += 1
        else:
            existing.name = spec.name
            existing.category = category
            existing.default_params = spec.default_params
            existing.description = spec.description
    return count


async def seed_assets(db) -> int:
    count = 0
    for a in SAMPLE_ASSETS:
        existing = await db.scalar(
            select(Asset).where(Asset.exchange == a["exchange"], Asset.symbol == a["symbol"])
        )
        if existing is None:
            db.add(Asset(**a))
            count += 1
    return count


async def main() -> None:
    await create_all_dev()  # dev convenience; prod uses Alembic
    async with async_session_factory() as db:
        n_ind = await seed_indicators(db)
        n_asset = await seed_assets(db)
        await db.commit()
    print(f"Seeded {n_ind} new indicators and {n_asset} new assets.")


if __name__ == "__main__":
    asyncio.run(main())

"""Full vertical slice: synthetic candles → strategy → backtest execution →
persisted report. Exercises engine ↔ service ↔ DB without HTTP timing."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import pytest

from app.models.enums import BacktestStatus, Exchange, Timeframe


@pytest.fixture
async def _db():
    # Reuse the client fixture's DB setup by creating schema directly.
    from app.database.base import Base
    from app.database.session import async_session_factory, engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with async_session_factory() as session:
        yield session


async def test_backtest_runs_end_to_end(_db):
    from app.models.asset import Asset
    from app.models.historical_price import HistoricalPrice
    from app.models.strategy import Strategy
    from app.models.user import User
    from app.schemas.backtest import BacktestConfig, BacktestCreate
    from app.services import backtest_service

    db = _db
    user = User(email="bt@example.com", hashed_password="x")
    asset = Asset(symbol="BTC/USDT", base_asset="BTC", quote_asset="USDT", exchange=Exchange.BINANCE)
    db.add_all([user, asset])
    await db.commit()
    await db.refresh(user)
    await db.refresh(asset)

    # Oscillating price series so RSI dips below 30 and rises above 70.
    start = datetime(2024, 1, 1, tzinfo=UTC)
    for i in range(300):
        price = 100 + 20 * math.sin(i / 8)
        db.add(
            HistoricalPrice(
                asset_id=asset.id,
                timeframe=Timeframe.H1,
                open_time=start + timedelta(hours=i),
                open=price,
                high=price + 1,
                low=price - 1,
                close=price,
                volume=10,
            )
        )
    strategy = Strategy(
        user_id=user.id,
        name="RSI MR",
        rules={
            "direction": "long_only",
            "indicators": [{"id": "rsi", "instance": "rsi_14", "params": {"period": 14}}],
            "entry": {
                "op": "and",
                "conditions": [
                    {"left": {"type": "indicator", "ref": "rsi_14.rsi"}, "op": "<",
                     "right": {"type": "value", "value": 30}}
                ],
            },
            "exit": {
                "op": "or",
                "conditions": [
                    {"left": {"type": "indicator", "ref": "rsi_14.rsi"}, "op": ">",
                     "right": {"type": "value", "value": 70}}
                ],
            },
            "risk": {"position_sizing": {"type": "percent_equity", "value": 100}},
        },
    )
    db.add(strategy)
    await db.commit()
    await db.refresh(strategy)

    backtest = await backtest_service.create_backtest(
        db,
        user.id,
        BacktestCreate(
            strategy_id=strategy.id,
            asset_id=asset.id,
            timeframe=Timeframe.H1,
            start_date=start,
            end_date=start + timedelta(hours=300),
            initial_capital=10_000.0,
            config=BacktestConfig(),
        ),
    )
    assert backtest.status == BacktestStatus.QUEUED

    user_id = user.id
    backtest_id = backtest.id

    # Run the background job body directly (its own session).
    await backtest_service.execute_backtest(backtest_id)

    # Read back through a FRESH session, exactly as a real HTTP request would
    # (the fixture session's identity map still holds the stale QUEUED row).
    from app.database.session import async_session_factory

    async with async_session_factory() as read_db:
        _, report, trades = await backtest_service.get_results(read_db, user_id, backtest_id)
    assert report.num_trades is not None
    assert set(report.metrics).issuperset(
        {"total_return", "sharpe_ratio", "max_drawdown", "win_rate", "num_trades"}
    )
    assert len(report.equity_curve) > 0
    # Oscillating series must trigger at least one RSI round-trip.
    assert len(trades) >= 1

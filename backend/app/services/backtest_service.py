"""Backtest orchestration: the 202-Accepted + poll job lifecycle (docs/02).

`create_backtest` validates and persists a QUEUED job. `execute_backtest`
runs off the request in its own session, offloading the CPU-bound engine to a
threadpool so the event loop is never blocked (docs/01 async boundary).
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi.concurrency import run_in_threadpool
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictStateError, NotFoundError
from app.database.session import async_session_factory
from app.models.asset import Asset
from app.models.backtest import Backtest
from app.models.enums import BacktestStatus, TradeSide
from app.models.report import Report
from app.models.strategy import Strategy
from app.models.trade import Trade
from app.schemas.backtest import BacktestCreate
from app.services.candles import load_candles
from app.services.engine import run_backtest

settings = get_settings()


async def create_backtest(db: AsyncSession, user_id: int, payload: BacktestCreate) -> Backtest:
    strategy = await db.get(Strategy, payload.strategy_id)
    if strategy is None or strategy.user_id != user_id:
        raise NotFoundError("Strategy not found")
    asset = await db.get(Asset, payload.asset_id)
    if asset is None:
        raise NotFoundError("Asset not found")

    backtest = Backtest(
        user_id=user_id,
        strategy_id=payload.strategy_id,
        asset_id=payload.asset_id,
        timeframe=payload.timeframe,
        start_date=payload.start_date,
        end_date=payload.end_date,
        initial_capital=payload.initial_capital,
        config=payload.config.model_dump(exclude_none=True),
        status=BacktestStatus.QUEUED,
    )
    db.add(backtest)
    await db.commit()
    await db.refresh(backtest)
    return backtest


async def get_owned_backtest(db: AsyncSession, user_id: int, backtest_id: int) -> Backtest:
    backtest = await db.get(Backtest, backtest_id)
    if backtest is None or backtest.user_id != user_id:
        raise NotFoundError("Backtest not found")
    return backtest


async def list_backtests(
    db: AsyncSession, user_id: int, *, offset: int, limit: int
) -> tuple[list[Backtest], int]:
    total = await db.scalar(
        select(func.count()).select_from(Backtest).where(Backtest.user_id == user_id)
    )
    result = await db.execute(
        select(Backtest)
        .where(Backtest.user_id == user_id)
        .order_by(Backtest.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all()), int(total or 0)


async def get_results(
    db: AsyncSession, user_id: int, backtest_id: int
) -> tuple[Backtest, Report, list[Trade]]:
    backtest = await get_owned_backtest(db, user_id, backtest_id)
    if backtest.status != BacktestStatus.COMPLETED:
        raise ConflictStateError(
            f"Backtest is '{backtest.status}', results not available yet"
        )
    report = await db.scalar(select(Report).where(Report.backtest_id == backtest_id))
    if report is None:
        raise NotFoundError("Report not found for this backtest")
    trades = list(
        (
            await db.execute(
                select(Trade)
                .where(Trade.backtest_id == backtest_id)
                .order_by(Trade.bar_index.asc())
            )
        )
        .scalars()
        .all()
    )
    return backtest, report, trades


# ── Background execution ──────────────────────────────────────────────────────
async def execute_backtest(backtest_id: int) -> None:
    """Runs as a background task with its own DB session."""
    async with async_session_factory() as db:
        backtest = await db.get(Backtest, backtest_id)
        if backtest is None or backtest.status != BacktestStatus.QUEUED:
            return
        strategy = await db.get(Strategy, backtest.strategy_id)
        try:
            backtest.status = BacktestStatus.RUNNING
            backtest.started_at = datetime.now(UTC)
            await db.commit()

            candles = await load_candles(
                db,
                asset_id=backtest.asset_id,
                timeframe=backtest.timeframe,
                start=backtest.start_date,
                end=backtest.end_date,
            )
            if candles.empty:
                raise ValueError("No candle data available for the requested range")

            cfg = backtest.config or {}
            result = await run_in_threadpool(
                run_backtest,
                candles,
                strategy.rules,
                initial_capital=float(backtest.initial_capital),
                taker_fee_rate=cfg.get("taker_fee_rate", settings.backtest_default_taker_fee_rate),
                slippage_pct=cfg.get("slippage_pct", settings.backtest_default_slippage_pct),
            )
            await _persist_results(db, backtest, result)

            backtest.status = BacktestStatus.COMPLETED
            backtest.finished_at = datetime.now(UTC)
            await db.commit()
        except Exception as exc:  # noqa: BLE001 — record failure, don't crash worker
            await db.rollback()
            backtest = await db.get(Backtest, backtest_id)
            if backtest is not None:
                backtest.status = BacktestStatus.FAILED
                backtest.error_message = str(exc)[:1000]
                backtest.finished_at = datetime.now(UTC)
                await db.commit()


def _as_dt(value) -> datetime | None:
    """Engine emits ISO8601 strings for trade times; the DateTime columns need
    datetime objects (SQLite is strict). Accept either."""
    if value is None or isinstance(value, datetime):
        return value
    return datetime.fromisoformat(value)


async def _persist_results(db: AsyncSession, backtest: Backtest, result) -> None:
    for t in result.trades:
        db.add(
            Trade(
                backtest_id=backtest.id,
                side=TradeSide(t["side"]),
                entry_time=_as_dt(t["entry_time"]),
                entry_price=t["entry_price"],
                exit_time=_as_dt(t.get("exit_time")),
                exit_price=t.get("exit_price"),
                quantity=t["quantity"],
                fees=t.get("fees", 0),
                slippage=t.get("slippage", 0),
                pnl=t.get("pnl"),
                pnl_pct=t.get("pnl_pct"),
                exit_reason=t.get("exit_reason"),
                bar_index=t.get("bar_index"),
            )
        )
    m = result.metrics
    db.add(
        Report(
            backtest_id=backtest.id,
            metrics=m,
            equity_curve=result.equity_curve,
            total_return=m.get("total_return"),
            sharpe_ratio=m.get("sharpe_ratio"),
            max_drawdown=m.get("max_drawdown"),
            win_rate=m.get("win_rate"),
            profit_factor=m.get("profit_factor"),
            num_trades=m.get("num_trades"),
        )
    )

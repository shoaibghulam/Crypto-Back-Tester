from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, status

from app.api.deps import CurrentUser, DbDep, Pagination
from app.schemas.backtest import (
    BacktestCreate,
    BacktestRead,
    BacktestResultRead,
    BacktestStatusRead,
    TradeRead,
)
from app.schemas.common import Envelope, ok, paginated
from app.services import backtest_service

router = APIRouter(prefix="/backtests", tags=["backtests"])


@router.post("", response_model=Envelope[BacktestRead], status_code=status.HTTP_202_ACCEPTED)
async def create(
    db: DbDep, user: CurrentUser, payload: BacktestCreate, background: BackgroundTasks
) -> Envelope[BacktestRead]:
    """Create a backtest job (202). Execution happens off-request; poll status."""
    backtest = await backtest_service.create_backtest(db, user.id, payload)
    background.add_task(backtest_service.execute_backtest, backtest.id)
    return ok(BacktestRead.model_validate(backtest))


@router.get("", response_model=Envelope[list[BacktestRead]])
async def list_(db: DbDep, user: CurrentUser, page: Pagination) -> Envelope[list[BacktestRead]]:
    items, total = await backtest_service.list_backtests(
        db, user.id, offset=page.offset, limit=page.limit
    )
    return paginated(
        [BacktestRead.model_validate(b) for b in items],
        total=total,
        page=page.page,
        limit=page.limit,
    )


@router.get("/{backtest_id}", response_model=Envelope[BacktestRead])
async def get(db: DbDep, user: CurrentUser, backtest_id: int) -> Envelope[BacktestRead]:
    backtest = await backtest_service.get_owned_backtest(db, user.id, backtest_id)
    return ok(BacktestRead.model_validate(backtest))


@router.get("/{backtest_id}/status", response_model=Envelope[BacktestStatusRead])
async def get_status(
    db: DbDep, user: CurrentUser, backtest_id: int
) -> Envelope[BacktestStatusRead]:
    backtest = await backtest_service.get_owned_backtest(db, user.id, backtest_id)
    return ok(BacktestStatusRead.model_validate(backtest))


@router.get("/{backtest_id}/results", response_model=Envelope[BacktestResultRead])
async def get_results(
    db: DbDep, user: CurrentUser, backtest_id: int
) -> Envelope[BacktestResultRead]:
    backtest, report, trades = await backtest_service.get_results(db, user.id, backtest_id)
    result = BacktestResultRead(
        backtest=BacktestRead.model_validate(backtest),
        metrics=report.metrics,
        equity_curve=report.equity_curve,
        trades=[TradeRead.model_validate(t) for t in trades],
    )
    return ok(result)

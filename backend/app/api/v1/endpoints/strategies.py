from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbDep, Pagination
from app.schemas.common import Envelope, ok, paginated
from app.schemas.strategy import StrategyCreate, StrategyRead, StrategyUpdate
from app.services import strategy_service

router = APIRouter(prefix="/strategies", tags=["strategies"])


@router.post("", response_model=Envelope[StrategyRead], status_code=status.HTTP_201_CREATED)
async def create(db: DbDep, user: CurrentUser, payload: StrategyCreate) -> Envelope[StrategyRead]:
    strategy = await strategy_service.create_strategy(db, user.id, payload)
    return ok(StrategyRead.model_validate(strategy))


@router.get("", response_model=Envelope[list[StrategyRead]])
async def list_(db: DbDep, user: CurrentUser, page: Pagination) -> Envelope[list[StrategyRead]]:
    items, total = await strategy_service.list_strategies(
        db, user.id, offset=page.offset, limit=page.limit
    )
    return paginated(
        [StrategyRead.model_validate(s) for s in items],
        total=total,
        page=page.page,
        limit=page.limit,
    )


@router.get("/{strategy_id}", response_model=Envelope[StrategyRead])
async def get(db: DbDep, user: CurrentUser, strategy_id: int) -> Envelope[StrategyRead]:
    strategy = await strategy_service.get_owned_strategy(db, user.id, strategy_id)
    return ok(StrategyRead.model_validate(strategy))


@router.patch("/{strategy_id}", response_model=Envelope[StrategyRead])
async def update(
    db: DbDep, user: CurrentUser, strategy_id: int, payload: StrategyUpdate
) -> Envelope[StrategyRead]:
    strategy = await strategy_service.update_strategy(db, user.id, strategy_id, payload)
    return ok(StrategyRead.model_validate(strategy))


@router.delete("/{strategy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(db: DbDep, user: CurrentUser, strategy_id: int) -> Response:
    await strategy_service.delete_strategy(db, user.id, strategy_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

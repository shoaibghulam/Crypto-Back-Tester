"""Strategy CRUD with ownership scoping and engine-level DSL validation."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError_
from app.models.strategy import Strategy
from app.schemas.strategy import StrategyCreate, StrategyUpdate
from app.services.engine import StrategyValidationError, validate_strategy


def _validate_rules(rules: dict) -> None:
    """Semantic validation via the engine (refs resolve, operators known)."""
    try:
        validate_strategy(rules)
    except StrategyValidationError as exc:
        raise ValidationError_(f"Invalid strategy rules: {exc}") from exc


async def create_strategy(db: AsyncSession, user_id: int, payload: StrategyCreate) -> Strategy:
    rules = payload.rules.model_dump()
    _validate_rules(rules)
    exists = await db.execute(
        select(Strategy).where(Strategy.user_id == user_id, Strategy.name == payload.name)
    )
    if exists.scalar_one_or_none():
        raise ConflictError("You already have a strategy with this name")
    strategy = Strategy(
        user_id=user_id,
        name=payload.name,
        description=payload.description,
        rules=rules,
    )
    db.add(strategy)
    await db.commit()
    await db.refresh(strategy)
    return strategy


async def get_owned_strategy(db: AsyncSession, user_id: int, strategy_id: int) -> Strategy:
    strategy = await db.get(Strategy, strategy_id)
    if strategy is None or strategy.user_id != user_id:
        raise NotFoundError("Strategy not found")
    return strategy


async def list_strategies(
    db: AsyncSession, user_id: int, *, offset: int, limit: int
) -> tuple[list[Strategy], int]:
    total = await db.scalar(
        select(func.count()).select_from(Strategy).where(Strategy.user_id == user_id)
    )
    result = await db.execute(
        select(Strategy)
        .where(Strategy.user_id == user_id)
        .order_by(Strategy.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list(result.scalars().all()), int(total or 0)


async def update_strategy(
    db: AsyncSession, user_id: int, strategy_id: int, payload: StrategyUpdate
) -> Strategy:
    strategy = await get_owned_strategy(db, user_id, strategy_id)
    data = payload.model_dump(exclude_unset=True)
    if "rules" in data and data["rules"] is not None:
        _validate_rules(data["rules"])
        strategy.version += 1
    for field, value in data.items():
        setattr(strategy, field, value)
    await db.commit()
    await db.refresh(strategy)
    return strategy


async def delete_strategy(db: AsyncSession, user_id: int, strategy_id: int) -> None:
    strategy = await get_owned_strategy(db, user_id, strategy_id)
    await db.delete(strategy)
    await db.commit()

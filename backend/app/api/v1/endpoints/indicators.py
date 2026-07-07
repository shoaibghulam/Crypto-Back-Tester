from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser, DbDep
from app.models.indicator import Indicator
from app.schemas.common import Envelope, ok
from app.schemas.indicator import IndicatorRead

router = APIRouter(prefix="/indicators", tags=["indicators"])


@router.get("", response_model=Envelope[list[IndicatorRead]])
async def list_indicators(db: DbDep, user: CurrentUser) -> Envelope[list[IndicatorRead]]:
    """The catalog of available indicators + their default params, used by the
    frontend Strategy Builder to render configurable indicator blocks."""
    result = await db.execute(select(Indicator).order_by(Indicator.slug))
    return ok([IndicatorRead.model_validate(i) for i in result.scalars().all()])

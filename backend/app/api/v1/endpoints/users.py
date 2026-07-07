from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbDep
from app.schemas.common import Envelope, ok
from app.schemas.user import UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=Envelope[UserRead])
async def get_me(user: CurrentUser) -> Envelope[UserRead]:
    return ok(UserRead.model_validate(user))


@router.patch("/me", response_model=Envelope[UserRead])
async def update_me(db: DbDep, user: CurrentUser, payload: UserUpdate) -> Envelope[UserRead]:
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(user, field, value)
    await db.commit()
    await db.refresh(user)
    return ok(UserRead.model_validate(user))

from __future__ import annotations

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbDep
from app.schemas.auth import LoginRequest, RefreshRequest, RegisterRequest, TokenPair
from app.schemas.common import Envelope, ok
from app.schemas.user import UserRead
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=Envelope[UserRead], status_code=status.HTTP_201_CREATED)
async def register(db: DbDep, payload: RegisterRequest) -> Envelope[UserRead]:
    user = await auth_service.register(db, payload)
    return ok(UserRead.model_validate(user))


@router.post("/login", response_model=Envelope[TokenPair])
async def login(db: DbDep, payload: LoginRequest) -> Envelope[TokenPair]:
    user = await auth_service.authenticate(db, payload.email, payload.password)
    return ok(auth_service.issue_tokens(user))


@router.post("/refresh", response_model=Envelope[TokenPair])
async def refresh(db: DbDep, payload: RefreshRequest) -> Envelope[TokenPair]:
    return ok(await auth_service.refresh_tokens(db, payload.refresh_token))


@router.get("/me", response_model=Envelope[UserRead])
async def me(user: CurrentUser) -> Envelope[UserRead]:
    return ok(UserRead.model_validate(user))

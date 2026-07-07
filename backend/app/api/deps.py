"""Shared FastAPI dependencies: auth chain and pagination.

get_current_user → get_current_active_verified_user → require_admin form the
role/verification ladder used to protect routes (docs/02).
"""

from __future__ import annotations

from typing import Annotated

import jwt
from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import AuthenticationError, PermissionError_
from app.core.security import decode_token
from app.database.session import get_db
from app.models.enums import UserRole
from app.models.user import User
from app.schemas.common import PageParams
from app.services import auth_service

settings = get_settings()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_v1_prefix}/auth/login")

DbDep = Annotated[AsyncSession, Depends(get_db)]


async def get_current_user(
    db: DbDep, token: Annotated[str, Depends(oauth2_scheme)]
) -> User:
    try:
        payload = decode_token(token, expected_type="access")
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired access token") from exc
    user = await auth_service.get_user_by_id(db, int(payload["sub"]))
    if user is None or not user.is_active:
        raise AuthenticationError("User not found or inactive")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_current_active_verified_user(user: CurrentUser) -> User:
    if not user.is_verified:
        raise PermissionError_("Email verification required")
    return user


VerifiedUser = Annotated[User, Depends(get_current_active_verified_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN:
        raise PermissionError_("Administrator access required")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
Pagination = Annotated[PageParams, Depends()]

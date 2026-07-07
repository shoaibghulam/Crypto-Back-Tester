"""Standard response envelope + pagination (docs/02).

Every endpoint returns {success, data, error, meta}. Success responses use
`ok(...)`; errors are produced centrally by the exception handlers.
"""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginationMeta(BaseModel):
    total: int
    page: int
    limit: int
    pages: int


class ResponseMeta(BaseModel):
    pagination: PaginationMeta | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: object | None = None


class Envelope(BaseModel, Generic[T]):
    success: bool = True
    data: T | None = None
    error: ErrorDetail | None = None
    meta: ResponseMeta | None = None


def ok(data: T, meta: ResponseMeta | None = None) -> Envelope[T]:
    return Envelope[T](success=True, data=data, meta=meta)


def paginated(items: list[T], *, total: int, page: int, limit: int) -> Envelope[list[T]]:
    pages = (total + limit - 1) // limit if limit else 0
    return Envelope[list[T]](
        success=True,
        data=items,
        meta=ResponseMeta(
            pagination=PaginationMeta(total=total, page=page, limit=limit, pages=pages)
        ),
    )


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    limit: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.limit

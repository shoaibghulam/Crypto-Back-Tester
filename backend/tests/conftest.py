"""Test config: point the app at a throwaway SQLite DB and expose an async
HTTP client bound to the ASGI app (no network)."""

from __future__ import annotations

import os

import pytest

# Configure settings BEFORE importing the app (module-level engine reads them).
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test_backtester.db")
os.environ.setdefault("ENVIRONMENT", "development")


@pytest.fixture
async def client():
    import httpx

    from app.database.session import create_all_dev, engine
    from app.database.base import Base
    from app.main import app

    # Fresh schema per test session run.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await create_all_dev()

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

from fastapi import APIRouter

from app.api.v1.endpoints import (
    assets,
    auth,
    backtests,
    indicators,
    reports,
    strategies,
    users,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(strategies.router)
api_router.include_router(backtests.router)
api_router.include_router(reports.router)
api_router.include_router(assets.router)
api_router.include_router(indicators.router)

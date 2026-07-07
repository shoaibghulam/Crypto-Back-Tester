"""Import all models so they register on Base.metadata (Alembic autogenerate,
create_all_dev, and relationship string-resolution all depend on this)."""

from app.models.asset import Asset
from app.models.backtest import Backtest
from app.models.historical_price import HistoricalPrice
from app.models.indicator import Indicator
from app.models.report import Report
from app.models.strategy import Strategy
from app.models.subscription import Subscription
from app.models.trade import Trade
from app.models.user import User

__all__ = [
    "Asset",
    "Backtest",
    "HistoricalPrice",
    "Indicator",
    "Report",
    "Strategy",
    "Subscription",
    "Trade",
    "User",
]

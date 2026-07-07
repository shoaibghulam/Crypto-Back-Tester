from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import Timeframe

if TYPE_CHECKING:
    from app.models.asset import Asset


class HistoricalPrice(Base):
    """OHLCV candles — the platform's largest table.

    Composite PK (asset_id, timeframe, open_time) IS the natural key: it
    enforces candle uniqueness, enables idempotent upserts, and directly
    serves the hot range-scan path (load candles for asset+timeframe+range).
    """

    __tablename__ = "historical_prices"

    asset_id: Mapped[int] = mapped_column(
        ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True
    )
    timeframe: Mapped[Timeframe] = mapped_column(
        Enum(Timeframe, name="timeframe"), primary_key=True
    )
    open_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)

    open: Mapped[float] = mapped_column(Numeric(24, 8), nullable=False)
    high: Mapped[float] = mapped_column(Numeric(24, 8), nullable=False)
    low: Mapped[float] = mapped_column(Numeric(24, 8), nullable=False)
    close: Mapped[float] = mapped_column(Numeric(24, 8), nullable=False)
    volume: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False)
    close_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    quote_volume: Mapped[float | None] = mapped_column(Numeric(30, 8))
    trades_count: Mapped[int | None] = mapped_column(Integer)

    asset: Mapped[Asset] = relationship(back_populates="prices")

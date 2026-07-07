from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship
from datetime import datetime

from app.database.base import Base
from app.models.enums import Exchange

if TYPE_CHECKING:
    from app.models.historical_price import HistoricalPrice


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("exchange", "symbol", name="uq_assets_exchange_symbol"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(30), index=True, nullable=False)  # BTC/USDT
    base_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    quote_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    exchange: Mapped[Exchange] = mapped_column(Enum(Exchange, name="exchange"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    prices: Mapped[list[HistoricalPrice]] = relationship(
        back_populates="asset", cascade="all, delete-orphan", passive_deletes=True
    )

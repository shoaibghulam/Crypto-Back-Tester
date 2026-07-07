from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import TradeSide

if TYPE_CHECKING:
    from app.models.backtest import Backtest


class Trade(Base):
    """Append-only record of a simulated round-trip trade."""

    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(primary_key=True)
    backtest_id: Mapped[int] = mapped_column(
        ForeignKey("backtests.id", ondelete="CASCADE"), index=True, nullable=False
    )
    side: Mapped[TradeSide] = mapped_column(Enum(TradeSide, name="trade_side"), nullable=False)
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    entry_price: Mapped[float] = mapped_column(Numeric(24, 8), nullable=False)
    exit_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    exit_price: Mapped[float | None] = mapped_column(Numeric(24, 8))
    quantity: Mapped[float] = mapped_column(Numeric(30, 8), nullable=False)
    fees: Mapped[float] = mapped_column(Numeric(24, 8), default=0, nullable=False)
    slippage: Mapped[float] = mapped_column(Numeric(24, 8), default=0, nullable=False)
    pnl: Mapped[float | None] = mapped_column(Numeric(24, 8))
    pnl_pct: Mapped[float | None] = mapped_column(Numeric(12, 6))
    exit_reason: Mapped[str | None] = mapped_column(String(40))  # signal|stop_loss|take_profit|end
    bar_index: Mapped[int | None] = mapped_column(Integer)

    backtest: Mapped[Backtest] = relationship(back_populates="trades")

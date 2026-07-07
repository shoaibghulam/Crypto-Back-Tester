from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, PortableJSON

if TYPE_CHECKING:
    from app.models.backtest import Backtest


class Report(Base):
    """One computed summary per backtest. Denormalizes the headline metrics
    into columns (for sorting/filtering) while keeping the full metric set +
    equity curve as JSON."""

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    backtest_id: Mapped[int] = mapped_column(
        ForeignKey("backtests.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    metrics: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    equity_curve: Mapped[list[dict[str, Any]]] = mapped_column(PortableJSON, nullable=False)

    # Denormalized headline metrics for list/sort without parsing JSON.
    total_return: Mapped[float | None] = mapped_column(Numeric(18, 6))
    sharpe_ratio: Mapped[float | None] = mapped_column(Numeric(18, 6))
    max_drawdown: Mapped[float | None] = mapped_column(Numeric(18, 6))
    win_rate: Mapped[float | None] = mapped_column(Numeric(10, 4))
    profit_factor: Mapped[float | None] = mapped_column(Numeric(18, 6))
    num_trades: Mapped[int | None] = mapped_column(Integer)

    export_pdf_path: Mapped[str | None] = mapped_column(String(255))
    export_csv_path: Mapped[str | None] = mapped_column(String(255))
    export_json_path: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    backtest: Mapped[Backtest] = relationship(back_populates="report")

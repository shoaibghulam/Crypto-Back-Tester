from __future__ import annotations

from typing import Any

from sqlalchemy import Enum, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, PortableJSON
from app.models.enums import IndicatorCategory


class Indicator(Base):
    """Read-mostly reference catalog, seeded from the engine's registry."""

    __tablename__ = "indicators"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[IndicatorCategory] = mapped_column(
        Enum(IndicatorCategory, name="indicator_category"), nullable=False
    )
    default_params: Mapped[dict[str, Any]] = mapped_column(PortableJSON, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

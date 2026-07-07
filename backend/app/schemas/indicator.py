from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.enums import IndicatorCategory


class IndicatorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    name: str
    category: IndicatorCategory
    default_params: dict[str, Any]
    description: str | None = None

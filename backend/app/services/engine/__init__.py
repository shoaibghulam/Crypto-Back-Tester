"""Framework-free backtesting engine for the crypto backtesting platform.

Pure functions over pandas/numpy. This package imports nothing from FastAPI,
SQLAlchemy, or ``app.*`` outside itself, so it can be used from an API layer, a
worker, tests, or a notebook without side effects.

Public API
----------
- :func:`run_backtest` — run a backtest, returning a :class:`BacktestResult`.
- :func:`validate_strategy` — validate a strategy DSL dict; raises
  :class:`StrategyValidationError`.
- :func:`list_indicators` — the catalog of supported indicators
  (:class:`IndicatorSpec`).
"""

from __future__ import annotations

from .dsl import validate_strategy
from .engine import run_backtest
from .indicators import list_indicators
from .types import (
    BacktestResult,
    EngineError,
    IndicatorSpec,
    ParamSpec,
    StrategyValidationError,
)

__all__ = [
    "run_backtest",
    "validate_strategy",
    "list_indicators",
    "BacktestResult",
    "IndicatorSpec",
    "ParamSpec",
    "StrategyValidationError",
    "EngineError",
]

"""Dataclasses and exceptions for the backtesting engine.

This module is intentionally free of any framework imports (no FastAPI,
SQLAlchemy, or ``app.*`` imports outside this package). It defines the public
data structures returned by the engine and the exception raised on invalid
strategy input.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Literal, Optional


# --------------------------------------------------------------------------- #
# Exceptions
# --------------------------------------------------------------------------- #
class EngineError(Exception):
    """Base class for all engine errors."""


class StrategyValidationError(EngineError):
    """Raised when a strategy JSON DSL document fails validation.

    Used at the API boundary to fail fast with a clear, user-facing message
    before any computation happens.
    """


# --------------------------------------------------------------------------- #
# Indicator catalog types
# --------------------------------------------------------------------------- #
IndicatorCategory = Literal["TREND", "MOMENTUM", "VOLATILITY", "VOLUME"]
ParamType = Literal["int", "float", "enum"]


@dataclass(frozen=True)
class ParamSpec:
    """Declarative description of a single indicator parameter.

    Drives form rendering and validation bounds for the Strategy Builder.
    """

    name: str
    type: ParamType
    default: Any
    min: Optional[float] = None
    max: Optional[float] = None
    choices: Optional[tuple[str, ...]] = None


@dataclass(frozen=True)
class IndicatorSpec:
    """Catalog entry for a supported indicator.

    The public fields (``slug``, ``name``, ``category``, ``default_params``,
    ``outputs``, ``description``) feed the DB seed and the ``/api/indicators``
    endpoint. ``params`` and ``compute`` are engine-internal: ``params`` carries
    the full validation surface and ``compute`` is the pure function that maps a
    candle DataFrame plus params to a dict of output-name -> pandas Series.
    """

    slug: str
    name: str
    category: IndicatorCategory
    default_params: dict[str, Any]
    outputs: list[str]
    description: str
    params: tuple[ParamSpec, ...] = field(default_factory=tuple)
    compute: Optional[Callable[..., dict[str, Any]]] = None


# --------------------------------------------------------------------------- #
# Backtest result
# --------------------------------------------------------------------------- #
@dataclass
class BacktestResult:
    """The complete, serializable output of a single backtest run.

    Attributes
    ----------
    trades:
        Closed round-trip trades. Each dict has keys: ``side``, ``entry_time``,
        ``entry_price``, ``exit_time``, ``exit_price``, ``quantity``, ``fees``,
        ``slippage``, ``pnl``, ``pnl_pct``, ``exit_reason``, ``bar_index``.
    equity_curve:
        One point per candle: ``{"time": <iso8601 str>, "equity": <float>}``.
    metrics:
        Report metrics keyed by: ``total_return``, ``net_profit``, ``win_rate``,
        ``loss_rate``, ``sharpe_ratio``, ``profit_factor``, ``max_drawdown``,
        ``average_trade``, ``num_trades``. May also carry a ``no_trades`` flag.
    """

    trades: list[dict[str, Any]]
    equity_curve: list[dict[str, Any]]
    metrics: dict[str, Any]

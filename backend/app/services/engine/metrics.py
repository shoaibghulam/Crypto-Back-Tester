"""Report metrics (doc section 6).

All formulas follow the design doc exactly, with crypto-correct Sharpe
annualization (365-day year scaled by timeframe) and explicit handling of
zero-division and open-trade edge cases. Values are plain Python floats/ints so
the result is JSON-serializable (``profit_factor`` uses ``None`` for the
undefined "no losers" case rather than infinity).
"""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd

# bars per day per timeframe -> periods_per_year = 365 * bars_per_day
_BARS_PER_DAY: dict[str, float] = {
    "1m": 1440, "3m": 480, "5m": 288, "15m": 96, "30m": 48,
    "1h": 24, "2h": 12, "4h": 6, "6h": 4, "8h": 3, "12h": 2, "1d": 1,
}
_SECONDS_PER_DAY = 86_400.0
_DEFAULT_PERIODS_PER_YEAR = 365.0  # daily fallback


def periods_per_year(timeframe: Optional[str], open_time: pd.Series) -> float:
    """Bars per year for Sharpe annualization.

    Prefers the explicit ``timeframe`` string; otherwise infers from the median
    spacing of ``open_time``. Falls back to a daily (365) factor.
    """
    if timeframe and timeframe in _BARS_PER_DAY:
        return 365.0 * _BARS_PER_DAY[timeframe]

    if open_time is not None and len(open_time) >= 3:
        times = pd.to_datetime(open_time, utc=True)
        deltas = times.diff().dropna().dt.total_seconds()
        med = float(deltas.median()) if len(deltas) else 0.0
        if med > 0:
            return 365.0 * (_SECONDS_PER_DAY / med)
    return _DEFAULT_PERIODS_PER_YEAR


def _sharpe(equity: np.ndarray, ppy: float, rf_annual: float = 0.0) -> Optional[float]:
    """Annualized Sharpe on per-bar returns; ``None`` when undefined."""
    if equity.size < 3:
        return None
    returns = equity[1:] / equity[:-1] - 1.0
    if returns.size < 2:
        return None
    rf_per_bar = (1.0 + rf_annual) ** (1.0 / ppy) - 1.0
    excess = returns - rf_per_bar
    std = float(np.std(excess, ddof=1))
    if std == 0.0 or not np.isfinite(std):
        return None
    return float(np.mean(excess) / std * np.sqrt(ppy))


def _max_drawdown_pct(equity: np.ndarray) -> float:
    """Maximum drawdown as a negative percentage in [-100, 0]."""
    if equity.size == 0:
        return 0.0
    peak = np.maximum.accumulate(equity)
    with np.errstate(divide="ignore", invalid="ignore"):
        dd = np.where(peak > 0, (peak - equity) / peak, 0.0)
    return -float(np.max(dd)) * 100.0


def compute_metrics(
    trades: list[dict[str, Any]],
    equity_values: np.ndarray,
    open_time: pd.Series,
    *,
    initial_capital: float,
    timeframe: Optional[str] = None,
    rf_annual: float = 0.0,
) -> dict[str, Any]:
    """Compute the 9 report metrics for a completed run."""
    equity = np.asarray(equity_values, dtype="float64")
    equity_final = float(equity[-1]) if equity.size else float(initial_capital)
    net_profit = equity_final - initial_capital
    total_return = (net_profit / initial_capital * 100.0) if initial_capital else 0.0

    num_trades = len(trades)
    ppy = periods_per_year(timeframe, open_time)

    if num_trades == 0:
        return {
            "total_return": total_return,
            "net_profit": net_profit,
            "win_rate": 0.0,
            "loss_rate": 0.0,
            "sharpe_ratio": _sharpe(equity, ppy, rf_annual),
            "profit_factor": None,
            "max_drawdown": _max_drawdown_pct(equity),
            "average_trade": 0.0,
            "num_trades": 0,
            "no_trades": True,
        }

    pnls = np.array([t["pnl"] for t in trades], dtype="float64")
    wins = pnls[pnls > 0]
    losses = pnls[pnls < 0]
    win_rate = len(wins) / num_trades * 100.0
    loss_rate = len(losses) / num_trades * 100.0

    gross_loss = float(np.abs(losses.sum()))
    profit_factor: Optional[float]
    if gross_loss == 0.0:
        profit_factor = None  # no losers -> undefined ("N/A")
    else:
        profit_factor = float(wins.sum()) / gross_loss

    return {
        "total_return": total_return,
        "net_profit": net_profit,
        "win_rate": win_rate,
        "loss_rate": loss_rate,
        "sharpe_ratio": _sharpe(equity, ppy, rf_annual),
        "profit_factor": profit_factor,
        "max_drawdown": _max_drawdown_pct(equity),
        "average_trade": float(pnls.mean()),
        "num_trades": num_trades,
        "no_trades": False,
    }

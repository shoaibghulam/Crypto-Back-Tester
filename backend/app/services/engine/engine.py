"""Backtest orchestration (doc sections 2, 5, 8).

Pipeline: normalize candles -> apply indicators -> evaluate entry/exit masks
(vectorized) -> O(N) scan pass that resolves signal entries/exits and intrabar
stop-loss / take-profit with the ``t+1`` open execution convention -> trades ->
equity curve -> metrics.

Lookahead safety: a signal computed from bar *t* executes at the open of bar
*t+1*. We implement this by pre-shifting the entry/exit masks by one bar
(``mask.shift(1)``) so that an action taken while scanning bar *i* uses only the
signal that was fully formed at bar *i-1*.
"""

from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd

from .dsl import eval_node, validate_strategy
from .indicators import OHLCV_FIELDS, REGISTRY
from .metrics import compute_metrics
from .types import BacktestResult, StrategyValidationError

_REQUIRED_COLUMNS = ("open", "high", "low", "close", "volume")


# --------------------------------------------------------------------------- #
# Candle normalization
# --------------------------------------------------------------------------- #
def _normalize_candles(candles: pd.DataFrame) -> pd.DataFrame:
    """Return a clean, positionally-indexed OHLCV frame with an open_time column.

    Accepts a frame with OHLCV columns and either an ``open_time`` column or a
    DatetimeIndex. Sorts by time, drops duplicate timestamps (keeping the last),
    casts OHLCV to float64, and resets to a 0..N-1 RangeIndex.
    """
    if not isinstance(candles, pd.DataFrame):
        raise StrategyValidationError("candles must be a pandas DataFrame.")

    df = candles.copy()
    if "open_time" not in df.columns:
        if isinstance(df.index, pd.DatetimeIndex):
            df = df.reset_index().rename(columns={df.index.name or "index": "open_time"})
            if "open_time" not in df.columns:
                df = df.rename(columns={df.columns[0]: "open_time"})
        else:
            raise StrategyValidationError(
                "candles must have an 'open_time' column or a DatetimeIndex."
            )

    missing = [c for c in _REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise StrategyValidationError(f"candles is missing columns: {missing}.")

    df["open_time"] = pd.to_datetime(df["open_time"], utc=True)
    for col in _REQUIRED_COLUMNS:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")

    df = df.sort_values("open_time").drop_duplicates("open_time", keep="last")
    df = df.reset_index(drop=True)
    return df


def _apply_indicators(df: pd.DataFrame, strategy: dict[str, Any]) -> pd.DataFrame:
    """Compute every declared indicator instance and add ``instance.output`` columns."""
    for inst in strategy.get("indicators", []):
        spec = REGISTRY[inst["id"]]
        params = dict(spec.default_params)
        params.update(inst.get("params") or {})
        outputs = spec.compute(df, **params)  # type: ignore[misc]
        instance = inst["instance"]
        for name, series in outputs.items():
            df[f"{instance}.{name}"] = pd.Series(series).astype("float64").to_numpy()
    return df


# --------------------------------------------------------------------------- #
# Position sizing
# --------------------------------------------------------------------------- #
def _position_quantity(
    sizing: dict[str, Any],
    equity: float,
    fill_price: float,
    stop_price: Optional[float],
) -> float:
    """Quantity to trade given the sizing config, current equity and fill price."""
    mode = sizing.get("type", "percent_equity")
    if fill_price <= 0:
        return 0.0

    if mode == "fixed_units":
        return max(float(sizing.get("value", 0.0)), 0.0)
    if mode == "fixed_amount":
        cash = min(float(sizing.get("value", 0.0)), equity)
        return max(cash, 0.0) / fill_price
    if mode == "fixed_fractional" and stop_price is not None:
        risk_pct = float(sizing.get("value", 1.0)) / 100.0
        per_unit_risk = abs(fill_price - stop_price)
        if per_unit_risk > 0:
            return max(equity * risk_pct, 0.0) / per_unit_risk
    # percent_equity (default) and fixed_fractional fallback
    pct = float(sizing.get("value", 100.0)) / 100.0
    pct = min(max(pct, 0.0), 1.0)  # no implicit leverage
    return (equity * pct) / fill_price


# --------------------------------------------------------------------------- #
# Scan pass
# --------------------------------------------------------------------------- #
def _run_scan(
    df: pd.DataFrame,
    entry_exec: np.ndarray,
    exit_exec: np.ndarray,
    *,
    direction: str,
    risk: dict[str, Any],
    initial_capital: float,
    taker_fee_rate: float,
    slippage_pct: float,
) -> tuple[list[dict[str, Any]], np.ndarray]:
    """Single O(N) chronological scan resolving entries, exits and SL/TP.

    ``entry_exec`` / ``exit_exec`` are the entry/exit masks already shifted by
    one bar, so index *i* being True means "act at the open of bar *i*".
    Returns ``(trades, equity_values)`` where ``equity_values`` is the per-bar
    mark-to-market account value.
    """
    n = len(df)
    open_ = df["open"].to_numpy()
    high = df["high"].to_numpy()
    low = df["low"].to_numpy()
    close = df["close"].to_numpy()
    times = df["open_time"]

    sizing = risk.get("position_sizing") or {"type": "percent_equity", "value": 100.0}
    sl_pct = risk.get("stop_loss_pct")
    tp_pct = risk.get("take_profit_pct")
    allow_short = direction in ("short_only", "long_short")

    cash = float(initial_capital)
    qty = 0.0
    side: Optional[str] = None
    entry_fill = entry_fee = 0.0
    entry_idx = 0
    stop_price: Optional[float] = None
    target_price: Optional[float] = None

    trades: list[dict[str, Any]] = []
    equity = np.empty(n, dtype="float64")

    def _account_value(i: int) -> float:
        if side is None:
            return cash
        signed = qty if side == "long" else -qty
        return cash + signed * close[i]

    def _open(i: int, new_side: str) -> None:
        nonlocal cash, qty, side, entry_fill, entry_fee, entry_idx
        nonlocal stop_price, target_price
        raw = open_[i]
        fill = raw * (1 + slippage_pct) if new_side == "long" else raw * (1 - slippage_pct)
        stop = _stop_for(fill, new_side)
        equity_now = cash
        size = _position_quantity(sizing, equity_now, fill, stop)
        if size <= 0 or fill <= 0:
            return
        notional = size * fill
        fee = notional * taker_fee_rate
        if new_side == "long":
            cash -= notional + fee
        else:  # short: receive proceeds
            cash += notional - fee
        qty = size
        side = new_side
        entry_fill = fill
        entry_fee = fee
        entry_idx = i
        stop_price = stop
        target_price = _target_for(fill, new_side)

    def _stop_for(fill: float, s: str) -> Optional[float]:
        if sl_pct is None:
            return None
        return fill * (1 - sl_pct / 100.0) if s == "long" else fill * (1 + sl_pct / 100.0)

    def _target_for(fill: float, s: str) -> Optional[float]:
        if tp_pct is None:
            return None
        return fill * (1 + tp_pct / 100.0) if s == "long" else fill * (1 - tp_pct / 100.0)

    def _close(i: int, raw_price: float, reason: str) -> None:
        nonlocal cash, qty, side, stop_price, target_price
        fill = raw_price * (1 - slippage_pct) if side == "long" else raw_price * (1 + slippage_pct)
        exit_notional = qty * fill
        exit_fee = exit_notional * taker_fee_rate
        if side == "long":
            cash += exit_notional - exit_fee
        else:
            cash -= exit_notional + exit_fee
        entry_notional = qty * entry_fill
        if side == "long":
            gross = (fill - entry_fill) * qty
        else:
            gross = (entry_fill - fill) * qty
        fees = entry_fee + exit_fee
        slip = abs(open_[i] - fill) * qty if reason == "signal" else 0.0
        pnl = gross - fees
        pnl_pct = (pnl / entry_notional * 100.0) if entry_notional else 0.0
        trades.append({
            "side": side,
            "entry_time": times.iloc[entry_idx].isoformat(),
            "entry_price": float(entry_fill),
            "exit_time": times.iloc[i].isoformat(),
            "exit_price": float(fill),
            "quantity": float(qty),
            "fees": float(fees),
            "slippage": float(slip),
            "pnl": float(pnl),
            "pnl_pct": float(pnl_pct),
            "exit_reason": reason,
            "bar_index": int(i),
        })
        qty = 0.0
        side = None
        stop_price = None
        target_price = None

    def _sl_tp_exit(i: int) -> bool:
        """Resolve intrabar SL/TP at bar i. Returns True if the trade closed."""
        if side == "long":
            hit_stop = stop_price is not None and low[i] <= stop_price
            hit_tp = target_price is not None and high[i] >= target_price
            if hit_stop:  # conservative: stop before target if both in-bar
                price = min(open_[i], stop_price) if open_[i] < stop_price else stop_price
                _close(i, price, "stop_loss")
                return True
            if hit_tp:
                price = max(open_[i], target_price) if open_[i] > target_price else target_price
                _close(i, price, "take_profit")
                return True
        elif side == "short":
            hit_stop = stop_price is not None and high[i] >= stop_price
            hit_tp = target_price is not None and low[i] <= target_price
            if hit_stop:
                price = max(open_[i], stop_price) if open_[i] > stop_price else stop_price
                _close(i, price, "stop_loss")
                return True
            if hit_tp:
                price = min(open_[i], target_price) if open_[i] < target_price else target_price
                _close(i, price, "take_profit")
                return True
        return False

    for i in range(n):
        if side is None:
            if entry_exec[i]:
                # An entry signal opens a short only for short_only strategies;
                # otherwise it opens a long.
                _open(i, "short" if direction == "short_only" else "long")
                if side is not None:
                    _sl_tp_exit(i)  # intrabar SL/TP can close on the entry bar
            elif exit_exec[i] and allow_short and direction == "long_short":
                # In long_short, an exit signal while flat opens a short.
                _open(i, "short")
                if side is not None:
                    _sl_tp_exit(i)
        else:
            # In position: the bar opens first, so a signal exit at the open
            # takes priority over intrabar SL/TP.
            closed = False
            if exit_exec[i]:
                _close(i, open_[i], "signal")
                closed = True
            if not closed:
                _sl_tp_exit(i)

        equity[i] = _account_value(i)

    # Mark-to-market any position still open at the end of the range.
    if side is not None:
        _close(n - 1, close[n - 1], "end_of_data")
        equity[n - 1] = cash

    return trades, equity


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def run_backtest(
    candles: pd.DataFrame,
    strategy: dict[str, Any],
    *,
    initial_capital: float = 10000.0,
    taker_fee_rate: float = 0.0004,
    slippage_pct: float = 0.0005,
) -> BacktestResult:
    """Run a single backtest and return trades, equity curve and metrics.

    Parameters
    ----------
    candles:
        OHLCV DataFrame with columns ``open, high, low, close, volume`` and
        either an ``open_time`` (UTC datetime) column or a DatetimeIndex.
    strategy:
        Strategy JSON DSL dict (doc section 4).
    initial_capital, taker_fee_rate, slippage_pct:
        Account and cost-model configuration.
    """
    validate_strategy(strategy)

    df = _normalize_candles(candles)
    if len(df) < 2:
        empty_equity = df["close"].to_numpy() if len(df) else np.array([], dtype="float64")
        metrics = compute_metrics(
            [], empty_equity if empty_equity.size else np.array([initial_capital]),
            df.get("open_time"), initial_capital=initial_capital,
            timeframe=strategy.get("timeframe"),
        )
        curve = _equity_curve(df, np.array([initial_capital] * len(df)))
        return BacktestResult(trades=[], equity_curve=curve, metrics=metrics)

    df = _apply_indicators(df, strategy)

    entry_mask = eval_node(strategy["entry"], df) if strategy.get("entry") else _false(df)
    exit_mask = eval_node(strategy["exit"], df) if strategy.get("exit") else _false(df)

    # t+1 execution: act at bar i on the signal formed at bar i-1.
    entry_exec = entry_mask.shift(1, fill_value=False).to_numpy(dtype=bool)
    exit_exec = exit_mask.shift(1, fill_value=False).to_numpy(dtype=bool)

    trades, equity_values = _run_scan(
        df, entry_exec, exit_exec,
        direction=strategy.get("direction", "long_only"),
        risk=strategy.get("risk") or {},
        initial_capital=initial_capital,
        taker_fee_rate=taker_fee_rate,
        slippage_pct=slippage_pct,
    )

    metrics = compute_metrics(
        trades, equity_values, df["open_time"],
        initial_capital=initial_capital,
        timeframe=strategy.get("timeframe"),
    )
    return BacktestResult(
        trades=trades,
        equity_curve=_equity_curve(df, equity_values),
        metrics=metrics,
    )


def _false(df: pd.DataFrame) -> pd.Series:
    return pd.Series(False, index=df.index, dtype=bool)


def _equity_curve(df: pd.DataFrame, equity_values: np.ndarray) -> list[dict[str, Any]]:
    if "open_time" not in df.columns or len(df) == 0:
        return []
    times = pd.to_datetime(df["open_time"], utc=True)
    return [
        {"time": t.isoformat(), "equity": float(e)}
        for t, e in zip(times, np.asarray(equity_values, dtype="float64"))
    ]

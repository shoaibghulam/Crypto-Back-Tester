"""End-to-end engine behaviour: trades, equity, metrics, costs, determinism."""

from __future__ import annotations

import numpy as np
import pytest

from app.services.engine import run_backtest
from conftest import dip_recovery_closes, make_candles

_METRIC_KEYS = {
    "total_return", "net_profit", "win_rate", "loss_rate", "sharpe_ratio",
    "profit_factor", "max_drawdown", "average_trade", "num_trades",
}


def test_rsi_strategy_produces_one_profitable_trade(v_shape_candles, rsi_strategy):
    result = run_backtest(v_shape_candles, rsi_strategy, initial_capital=10_000.0,
                          taker_fee_rate=0.0, slippage_pct=0.0)
    # V-shape: buy near the bottom, sell after RSI recovers > 70 -> exactly 1 trade.
    assert result.metrics["num_trades"] == 1
    trade = result.trades[0]
    assert trade["side"] == "long"
    assert trade["exit_reason"] in {"signal", "end_of_data"}
    assert trade["pnl"] > 0
    assert result.metrics["net_profit"] > 0
    assert result.metrics["total_return"] > 0


def test_all_metric_keys_present(v_shape_candles, rsi_strategy):
    result = run_backtest(v_shape_candles, rsi_strategy)
    assert _METRIC_KEYS.issubset(result.metrics.keys())


def test_equity_curve_shape_and_iso_times(v_shape_candles, rsi_strategy):
    result = run_backtest(v_shape_candles, rsi_strategy)
    assert len(result.equity_curve) == len(v_shape_candles)
    first = result.equity_curve[0]
    assert set(first.keys()) == {"time", "equity"}
    assert "T" in first["time"]  # iso8601
    assert isinstance(first["equity"], float)


def test_no_signal_strategy_is_flat_with_zero_trades():
    closes = np.linspace(100.0, 120.0, 40)
    df = make_candles(closes)
    strategy = {
        "name": "never", "direction": "long_only",
        "indicators": [{"id": "rsi", "instance": "rsi_14", "params": {"period": 14}}],
        # RSI can never be below -1, so no entry ever fires.
        "entry": {"left": {"type": "indicator", "ref": "rsi_14.rsi"},
                  "op": "<", "right": {"type": "value", "value": -1}},
        "exit": {"left": {"type": "indicator", "ref": "rsi_14.rsi"},
                 "op": ">", "right": {"type": "value", "value": 200}},
    }
    result = run_backtest(df, strategy, initial_capital=10_000.0)
    assert result.metrics["num_trades"] == 0
    assert result.metrics["no_trades"] is True
    equities = [pt["equity"] for pt in result.equity_curve]
    assert all(e == pytest.approx(10_000.0) for e in equities)


def _always_in_strategy() -> dict:
    return {
        "name": "buy-and-hold", "direction": "long_only",
        "indicators": [],
        # close > 0 is always true -> enter on bar 1 (t+1), hold to the end.
        "entry": {"left": {"type": "price", "field": "close"},
                  "op": ">", "right": {"type": "value", "value": 0}},
        "exit": {"left": {"type": "price", "field": "close"},
                 "op": "<", "right": {"type": "value", "value": 0}},
        "risk": {"position_sizing": {"type": "percent_equity", "value": 100}},
    }


def test_zero_cost_buy_and_hold_matches_price_move():
    closes = np.linspace(100.0, 200.0, 30)
    df = make_candles(closes)
    result = run_backtest(df, _always_in_strategy(), initial_capital=10_000.0,
                          taker_fee_rate=0.0, slippage_pct=0.0)
    # Entry executes at open of bar 1; hold to final close.
    entry_fill = df["open"].iloc[1]
    expected_return = (closes[-1] / entry_fill - 1.0) * 100.0
    assert result.metrics["total_return"] == pytest.approx(expected_return, rel=1e-9)
    assert result.metrics["net_profit"] > 0


def test_fees_strictly_reduce_net_profit():
    closes = np.linspace(100.0, 200.0, 30)
    df = make_candles(closes)
    strat = _always_in_strategy()
    no_cost = run_backtest(df, strat, taker_fee_rate=0.0, slippage_pct=0.0)
    with_fees = run_backtest(df, strat, taker_fee_rate=0.001, slippage_pct=0.0005)
    assert with_fees.metrics["net_profit"] < no_cost.metrics["net_profit"]
    assert with_fees.trades[0]["fees"] > 0


def test_stop_loss_caps_the_loss():
    # Price rises (entry fires) then crashes through a 5% stop.
    closes = np.concatenate([np.linspace(100.0, 110.0, 5), np.linspace(108.0, 80.0, 10)])
    lows = closes - 0.5
    df = make_candles(closes, lows=lows)
    strat = {
        "name": "sl", "direction": "long_only", "indicators": [],
        "entry": {"left": {"type": "price", "field": "close"},
                  "op": ">", "right": {"type": "value", "value": 0}},
        "exit": {"left": {"type": "price", "field": "close"},
                 "op": "<", "right": {"type": "value", "value": 0}},
        "risk": {"position_sizing": {"type": "percent_equity", "value": 100},
                 "stop_loss_pct": 5.0, "take_profit_pct": None},
    }
    result = run_backtest(df, strat, taker_fee_rate=0.0, slippage_pct=0.0)
    assert result.metrics["num_trades"] >= 1
    assert result.trades[0]["exit_reason"] == "stop_loss"
    # Loss is bounded near the 5% stop distance (not the full ~27% crash).
    assert result.trades[0]["pnl_pct"] == pytest.approx(-5.0, abs=1.0)


def test_take_profit_locks_in_gain():
    closes = np.linspace(100.0, 130.0, 20)
    highs = closes + 0.5
    df = make_candles(closes, highs=highs)
    strat = {
        "name": "tp", "direction": "long_only", "indicators": [],
        "entry": {"left": {"type": "price", "field": "close"},
                  "op": ">", "right": {"type": "value", "value": 0}},
        "exit": {"left": {"type": "price", "field": "close"},
                 "op": "<", "right": {"type": "value", "value": 0}},
        "risk": {"position_sizing": {"type": "percent_equity", "value": 100},
                 "stop_loss_pct": None, "take_profit_pct": 5.0},
    }
    result = run_backtest(df, strat, taker_fee_rate=0.0, slippage_pct=0.0)
    assert result.trades[0]["exit_reason"] == "take_profit"
    assert result.trades[0]["pnl_pct"] == pytest.approx(5.0, abs=1.0)


def test_determinism_same_inputs_same_outputs(v_shape_candles, rsi_strategy):
    r1 = run_backtest(v_shape_candles, rsi_strategy)
    r2 = run_backtest(v_shape_candles, rsi_strategy)
    assert r1.metrics == r2.metrics
    assert r1.trades == r2.trades
    assert r1.equity_curve == r2.equity_curve


def test_lookahead_probe_extra_shift_does_not_improve():
    # Shifting signals one extra bar should not turn a real edge into free money;
    # net profit must not increase relative to the correctly-timed run.
    closes = dip_recovery_closes()
    df = make_candles(closes)
    strat = {
        "name": "rsi", "direction": "long_only",
        "indicators": [{"id": "rsi", "instance": "r", "params": {"period": 14}}],
        "entry": {"left": {"type": "indicator", "ref": "r.rsi"}, "op": "<",
                  "right": {"type": "value", "value": 30}},
        "exit": {"left": {"type": "indicator", "ref": "r.rsi"}, "op": ">",
                 "right": {"type": "value", "value": 70}},
    }
    base = run_backtest(df, strat, taker_fee_rate=0.0, slippage_pct=0.0)
    # Prepend a duplicate first row to effectively delay signals by one bar.
    delayed_df = make_candles(np.concatenate([[closes[0]], closes]))
    delayed = run_backtest(delayed_df, strat, taker_fee_rate=0.0, slippage_pct=0.0)
    assert delayed.metrics["net_profit"] <= base.metrics["net_profit"] + 1e-6


def test_property_win_loss_rates_bounded(v_shape_candles, rsi_strategy):
    m = run_backtest(v_shape_candles, rsi_strategy).metrics
    assert 0.0 <= m["win_rate"] <= 100.0
    assert 0.0 <= m["loss_rate"] <= 100.0
    assert -100.0 <= m["max_drawdown"] <= 0.0

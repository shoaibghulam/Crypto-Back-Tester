"""DSL validation and evaluation, incl. lookahead-safe crossovers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.services.engine import validate_strategy
from app.services.engine.dsl import eval_node
from app.services.engine.types import StrategyValidationError


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def _base_strategy() -> dict:
    return {
        "name": "x", "direction": "long_only",
        "indicators": [{"id": "rsi", "instance": "rsi_14", "params": {"period": 14}}],
        "entry": {"left": {"type": "indicator", "ref": "rsi_14.rsi"},
                  "op": "<", "right": {"type": "value", "value": 30}},
        "exit": {"left": {"type": "indicator", "ref": "rsi_14.rsi"},
                 "op": ">", "right": {"type": "value", "value": 70}},
    }


def test_valid_strategy_passes():
    validate_strategy(_base_strategy())  # should not raise


def test_unknown_indicator_id_raises():
    s = _base_strategy()
    s["indicators"][0]["id"] = "supertrend"
    with pytest.raises(StrategyValidationError, match="Unknown indicator id"):
        validate_strategy(s)


def test_unknown_ref_raises():
    s = _base_strategy()
    s["entry"]["left"]["ref"] = "rsi_14.macd"  # rsi has no 'macd' output
    with pytest.raises(StrategyValidationError, match="does not match"):
        validate_strategy(s)


def test_unknown_operator_raises():
    s = _base_strategy()
    s["entry"]["op"] = "approximately_equals"
    with pytest.raises(StrategyValidationError, match="unknown operator"):
        validate_strategy(s)


def test_unknown_operand_type_raises():
    s = _base_strategy()
    s["entry"]["right"] = {"type": "oracle", "value": 30}
    with pytest.raises(StrategyValidationError, match="unknown operand type"):
        validate_strategy(s)


def test_bad_price_field_raises():
    s = _base_strategy()
    s["entry"]["right"] = {"type": "price", "field": "vwap"}
    with pytest.raises(StrategyValidationError, match="not an OHLCV field"):
        validate_strategy(s)


def test_malformed_tree_raises():
    s = _base_strategy()
    s["entry"] = {"foo": "bar"}
    with pytest.raises(StrategyValidationError, match="malformed"):
        validate_strategy(s)


def test_missing_entry_raises():
    s = _base_strategy()
    del s["entry"]
    with pytest.raises(StrategyValidationError, match="entry"):
        validate_strategy(s)


def test_unknown_direction_raises():
    s = _base_strategy()
    s["direction"] = "market_neutral"
    with pytest.raises(StrategyValidationError, match="Unknown direction"):
        validate_strategy(s)


# --------------------------------------------------------------------------- #
# Evaluation
# --------------------------------------------------------------------------- #
def test_crosses_above_fires_on_the_cross_bar_only():
    df = pd.DataFrame({
        "fast": [1.0, 1.0, 3.0, 4.0],
        "slow": [2.0, 2.0, 2.0, 2.0],
    })
    node = {"left": {"type": "indicator", "ref": "fast"},
            "op": "crosses_above",
            "right": {"type": "indicator", "ref": "slow"}}
    mask = eval_node(node, df)
    # fast goes 1,1,3,4 vs slow 2: cross completes at index 2 only.
    assert list(mask) == [False, False, True, False]


def test_crosses_below_fires_on_the_cross_bar_only():
    df = pd.DataFrame({
        "fast": [4.0, 4.0, 1.0, 0.0],
        "slow": [2.0, 2.0, 2.0, 2.0],
    })
    node = {"left": {"type": "indicator", "ref": "fast"},
            "op": "crosses_below",
            "right": {"type": "indicator", "ref": "slow"}}
    mask = eval_node(node, df)
    assert list(mask) == [False, False, True, False]


def test_crossover_uses_previous_bar_not_future():
    # A cross at index i must depend only on bars i and i-1 (lookahead-safe).
    df = pd.DataFrame({"fast": [1.0, 3.0, 1.0], "slow": [2.0, 2.0, 2.0]})
    node = {"left": {"type": "indicator", "ref": "fast"},
            "op": "crosses_above",
            "right": {"type": "indicator", "ref": "slow"}}
    mask = eval_node(node, df)
    # index 0 can never be a cross (no previous bar) -> False.
    assert mask.iloc[0] == False  # noqa: E712
    assert mask.iloc[1] == True   # noqa: E712  (1<=2 then 3>2)


def test_nan_comparisons_yield_false():
    df = pd.DataFrame({"a": [np.nan, np.nan, 5.0]})
    node = {"left": {"type": "indicator", "ref": "a"},
            "op": "<", "right": {"type": "value", "value": 10}}
    mask = eval_node(node, df)
    assert list(mask) == [False, False, True]


def test_and_or_combination():
    df = pd.DataFrame({"a": [1.0, 5.0, 9.0]})
    node = {"op": "or", "conditions": [
        {"left": {"type": "indicator", "ref": "a"}, "op": "<", "right": {"type": "value", "value": 2}},
        {"left": {"type": "indicator", "ref": "a"}, "op": ">", "right": {"type": "value", "value": 8}},
    ]}
    mask = eval_node(node, df)
    assert list(mask) == [True, False, True]

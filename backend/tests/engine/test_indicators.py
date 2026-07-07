"""Indicator correctness: length, lag/warm-up, and hand-computed values."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.services.engine import list_indicators
from app.services.engine.indicators import REGISTRY
from conftest import make_candles


def _compute(slug: str, df: pd.DataFrame, **params) -> dict:
    spec = REGISTRY[slug]
    merged = dict(spec.default_params)
    merged.update(params)
    return spec.compute(df, **merged)


def test_catalog_has_eight_indicators():
    specs = list_indicators()
    slugs = {s.slug for s in specs}
    assert slugs == {"sma", "ema", "rsi", "macd", "bbands", "atr", "vwap", "stoch_rsi"}
    for spec in specs:
        assert spec.name and spec.category in {"TREND", "MOMENTUM", "VOLATILITY", "VOLUME"}
        assert isinstance(spec.default_params, dict)
        assert isinstance(spec.outputs, list) and spec.outputs


def test_macd_outputs_named_correctly():
    assert REGISTRY["macd"].outputs == ["macd", "signal", "hist"]
    assert REGISTRY["bbands"].outputs == ["upper", "mid", "lower"]
    assert REGISTRY["stoch_rsi"].outputs == ["k", "d"]


def test_sma_matches_hand_computed_values():
    closes = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
    df = make_candles(closes)
    sma = _compute("sma", df, period=3)["sma"]
    # SMA(3): first two are warm-up NaN, then rolling means.
    assert np.isnan(sma.iloc[0]) and np.isnan(sma.iloc[1])
    assert sma.iloc[2] == pytest.approx(2.0)   # (1+2+3)/3
    assert sma.iloc[3] == pytest.approx(3.0)   # (2+3+4)/3
    assert sma.iloc[5] == pytest.approx(5.0)   # (4+5+6)/3
    assert len(sma) == len(closes)


def test_ema_first_value_and_recursion():
    closes = [1.0, 2.0, 3.0, 4.0, 5.0]
    df = make_candles(closes)
    ema = _compute("ema", df, period=3)["ema"]
    # pandas-ta seeds EMA(3) at index 2 with the SMA of the first 3 values.
    assert ema.iloc[2] == pytest.approx(2.0)
    alpha = 2 / (3 + 1)
    expected3 = alpha * 4.0 + (1 - alpha) * 2.0
    assert ema.iloc[3] == pytest.approx(expected3)
    assert len(ema) == len(closes)


def test_rsi_is_bounded_0_100():
    rng = np.random.default_rng(42)
    closes = 100 + np.cumsum(rng.normal(0, 1, 200))
    df = make_candles(closes)
    rsi = _compute("rsi", df, period=14)["rsi"].dropna()
    assert (rsi >= 0).all() and (rsi <= 100).all()


def test_rsi_all_gains_approaches_100():
    df = make_candles(np.arange(1, 40, dtype="float64"))
    rsi = _compute("rsi", df, period=14)["rsi"].dropna()
    assert rsi.iloc[-1] == pytest.approx(100.0, abs=1e-6)


def test_bbands_mid_equals_sma_and_bands_ordered():
    rng = np.random.default_rng(7)
    closes = 100 + np.cumsum(rng.normal(0, 1, 60))
    df = make_candles(closes)
    bb = _compute("bbands", df, period=20, stddev=2.0)
    sma = _compute("sma", df, period=20)["sma"]
    valid = bb["mid"].dropna().index
    assert np.allclose(bb["mid"].loc[valid], sma.loc[valid])
    assert (bb["upper"].loc[valid] >= bb["mid"].loc[valid]).all()
    assert (bb["lower"].loc[valid] <= bb["mid"].loc[valid]).all()


def test_atr_positive_and_lagged():
    rng = np.random.default_rng(3)
    closes = 100 + np.cumsum(rng.normal(0, 1, 60))
    df = make_candles(closes, highs=closes + 2, lows=closes - 2)
    atr = _compute("atr", df, period=14)["atr"]
    assert atr.iloc[0] != atr.iloc[0] or np.isnan(atr.iloc[0])  # warm-up NaN
    assert (atr.dropna() > 0).all()


def test_vwap_session_anchored_resets_each_day():
    # Two days of hourly candles; VWAP must reset at the day boundary.
    closes = np.concatenate([np.full(24, 100.0), np.full(24, 200.0)])
    df = make_candles(closes, freq="1h", highs=closes, lows=closes)
    vwap = _compute("vwap", df, anchor="D")["vwap"]
    # Day 1 constant price 100 -> vwap 100 throughout.
    assert vwap.iloc[0] == pytest.approx(100.0)
    assert vwap.iloc[23] == pytest.approx(100.0)
    # Day 2 resets: first bar of day 2 is 200, not blended with day 1.
    assert vwap.iloc[24] == pytest.approx(200.0)
    assert len(vwap) == len(closes)


def test_stoch_rsi_bounded_0_100():
    rng = np.random.default_rng(11)
    closes = 100 + np.cumsum(rng.normal(0, 1, 120))
    df = make_candles(closes)
    sr = _compute("stoch_rsi", df, rsi_period=14, stoch_period=14, k=3, d=3)
    for key in ("k", "d"):
        vals = sr[key].dropna()
        assert (vals >= 0).all() and (vals <= 100).all()

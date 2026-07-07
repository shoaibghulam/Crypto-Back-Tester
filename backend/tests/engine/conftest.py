"""Shared fixtures and path setup for engine tests.

The engine lives at ``backend/app/services/engine``. ``app`` and ``app.services``
have no ``__init__.py`` (they are PEP 420 namespace packages), so putting the
``backend`` directory on ``sys.path`` lets ``import app.services.engine`` resolve.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))


def make_candles(closes, *, start="2024-01-01", freq="1h", highs=None, lows=None,
                 opens=None, volume=None) -> pd.DataFrame:
    """Build an OHLCV DataFrame from a list/array of close prices.

    Opens default to the previous close (first open == first close). Highs/lows
    default to close +/- a small band so intrabar SL/TP tests are controllable.
    """
    closes = np.asarray(closes, dtype="float64")
    n = len(closes)
    times = pd.date_range(start=start, periods=n, freq=freq, tz="UTC")
    if opens is None:
        opens = np.empty(n, dtype="float64")
        opens[0] = closes[0]
        opens[1:] = closes[:-1]
    else:
        opens = np.asarray(opens, dtype="float64")
    if highs is None:
        highs = np.maximum(opens, closes) + 0.001
    else:
        highs = np.asarray(highs, dtype="float64")
    if lows is None:
        lows = np.minimum(opens, closes) - 0.001
    else:
        lows = np.asarray(lows, dtype="float64")
    if volume is None:
        volume = np.full(n, 1000.0, dtype="float64")
    else:
        volume = np.asarray(volume, dtype="float64")
    return pd.DataFrame({
        "open_time": times,
        "open": opens,
        "high": highs,
        "low": lows,
        "close": closes,
        "volume": volume,
    })


def dip_recovery_closes() -> np.ndarray:
    """Uptrend (RSI high) -> sharp dip (RSI<30 near the local bottom) ->
    strong recovery (RSI>70 well above the entry).

    On a monotonic decline RSI saturates to 0 on the first bar, so a plain
    V-shape would buy at the top. Warming up with an uptrend keeps RSI high so
    that "RSI<30" only fires part-way down the dip, near the bottom -> the
    round-trip is genuinely profitable for RSI mean reversion.
    """
    a = np.linspace(100.0, 120.0, 20)
    b = np.linspace(119.0, 98.0, 10)
    c = np.linspace(99.0, 160.0, 30)
    return np.concatenate([a, b, c])


@pytest.fixture
def v_shape_candles() -> pd.DataFrame:
    """Dip-and-recover candles yielding exactly one profitable long round-trip."""
    return make_candles(dip_recovery_closes())


@pytest.fixture
def rsi_strategy() -> dict:
    return {
        "name": "RSI Mean Reversion",
        "asset": "BTCUSDT",
        "timeframe": "1h",
        "direction": "long_only",
        "indicators": [
            {"id": "rsi", "instance": "rsi_14", "params": {"period": 14}}
        ],
        "entry": {
            "op": "and",
            "conditions": [
                {"left": {"type": "indicator", "ref": "rsi_14.rsi"},
                 "op": "<", "right": {"type": "value", "value": 30}}
            ],
        },
        "exit": {
            "op": "or",
            "conditions": [
                {"left": {"type": "indicator", "ref": "rsi_14.rsi"},
                 "op": ">", "right": {"type": "value", "value": 70}}
            ],
        },
        "risk": {
            "position_sizing": {"type": "percent_equity", "value": 100},
            "stop_loss_pct": None,
            "take_profit_pct": None,
        },
    }

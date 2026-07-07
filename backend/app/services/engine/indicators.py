"""Indicator layer: declarative registry + pandas-ta / numpy compute path.

The 8 supported indicators (sma, ema, rsi, macd, bbands, atr, vwap, stoch_rsi)
are registered as :class:`IndicatorSpec` metadata so the API and Strategy
Builder can discover parameters, defaults and outputs without code changes.

Compute backend: **pandas-ta** (MIT) for the 7 standard indicators and a
hand-rolled numpy/pandas implementation for session-anchored VWAP (pandas-ta /
TA-Lib have no point-in-time-correct VWAP). Everything sits behind a small
registry so a TA-Lib backend could be swapped in later per indicator.

All indicators are causal: value at bar *t* uses only candles <= *t*. Warm-up
bars are ``NaN`` and are treated as "no signal" by the engine.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
import pandas_ta as ta

from .types import IndicatorSpec, ParamSpec

# --------------------------------------------------------------------------- #
# Registry
# --------------------------------------------------------------------------- #
REGISTRY: dict[str, IndicatorSpec] = {}

OHLCV_FIELDS: tuple[str, ...] = ("open", "high", "low", "close", "volume")
_SOURCE_CHOICES: tuple[str, ...] = ("open", "high", "low", "close")


def register(spec: IndicatorSpec) -> None:
    """Register an indicator spec by its slug."""
    REGISTRY[spec.slug] = spec


def _pick(df: pd.DataFrame | None, prefix: str, index: pd.Index) -> pd.Series:
    """Select the first column of ``df`` whose name starts with ``prefix``.

    Returns an all-NaN series (aligned to ``index``) when the frame is missing
    the column (e.g. pandas-ta returned ``None`` for a too-short series).
    """
    if df is None:
        return pd.Series(np.nan, index=index, dtype="float64")
    for col in df.columns:
        if col.startswith(prefix):
            return df[col].astype("float64")
    return pd.Series(np.nan, index=index, dtype="float64")


def _as_series(result: Any, index: pd.Index) -> pd.Series:
    """Coerce a pandas-ta scalar-column result into a float Series."""
    if result is None:
        return pd.Series(np.nan, index=index, dtype="float64")
    return pd.Series(result, index=index).astype("float64")


# --------------------------------------------------------------------------- #
# Compute functions: (df, **params) -> dict[str, pd.Series]
# Output keys are the short names addressable by the DSL (e.g. "rsi", "macd").
# --------------------------------------------------------------------------- #
def _sma(df: pd.DataFrame, period: int = 20, source: str = "close") -> dict[str, pd.Series]:
    return {"sma": _as_series(ta.sma(df[source], length=int(period)), df.index)}


def _ema(df: pd.DataFrame, period: int = 20, source: str = "close") -> dict[str, pd.Series]:
    return {"ema": _as_series(ta.ema(df[source], length=int(period)), df.index)}


def _rsi(df: pd.DataFrame, period: int = 14, source: str = "close") -> dict[str, pd.Series]:
    return {"rsi": _as_series(ta.rsi(df[source], length=int(period)), df.index)}


def _macd(
    df: pd.DataFrame,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
    source: str = "close",
) -> dict[str, pd.Series]:
    out = ta.macd(df[source], fast=int(fast), slow=int(slow), signal=int(signal))
    return {
        "macd": _pick(out, "MACD_", df.index),
        "hist": _pick(out, "MACDh_", df.index),
        "signal": _pick(out, "MACDs_", df.index),
    }


def _bbands(
    df: pd.DataFrame,
    period: int = 20,
    stddev: float = 2.0,
    source: str = "close",
) -> dict[str, pd.Series]:
    out = ta.bbands(df[source], length=int(period), std=float(stddev))
    return {
        "lower": _pick(out, "BBL_", df.index),
        "mid": _pick(out, "BBM_", df.index),
        "upper": _pick(out, "BBU_", df.index),
    }


def _atr(df: pd.DataFrame, period: int = 14) -> dict[str, pd.Series]:
    out = ta.atr(df["high"], df["low"], df["close"], length=int(period))
    return {"atr": _as_series(out, df.index)}


def _vwap(df: pd.DataFrame, anchor: str = "D") -> dict[str, pd.Series]:
    """Session-anchored VWAP, reset each anchor window (hand-rolled).

    Cumulative typical-price * volume divided by cumulative volume within each
    anchor window (default one calendar day). Requires an ``open_time`` column
    of tz-aware/naive datetimes; the engine guarantees this.
    """
    tp = (df["high"] + df["low"] + df["close"]) / 3.0
    times = pd.to_datetime(df["open_time"], utc=True)
    grp = times.dt.floor(anchor)
    tpv = (tp * df["volume"]).groupby(grp.values).cumsum()
    cum_v = df["volume"].groupby(grp.values).cumsum()
    with np.errstate(divide="ignore", invalid="ignore"):
        vwap = tpv / cum_v.replace(0.0, np.nan)
    return {"vwap": pd.Series(vwap.to_numpy(), index=df.index, dtype="float64")}


def _stoch_rsi(
    df: pd.DataFrame,
    rsi_period: int = 14,
    stoch_period: int = 14,
    k: int = 3,
    d: int = 3,
    source: str = "close",
) -> dict[str, pd.Series]:
    out = ta.stochrsi(
        df[source],
        length=int(stoch_period),
        rsi_length=int(rsi_period),
        k=int(k),
        d=int(d),
    )
    return {
        "k": _pick(out, "STOCHRSIk", df.index),
        "d": _pick(out, "STOCHRSId", df.index),
    }


# --------------------------------------------------------------------------- #
# Registrations
# --------------------------------------------------------------------------- #
register(IndicatorSpec(
    slug="sma", name="Simple Moving Average", category="TREND",
    default_params={"period": 20, "source": "close"},
    outputs=["sma"],
    description="Arithmetic mean of the source price over the last N bars.",
    params=(
        ParamSpec("period", "int", 20, min=2, max=500),
        ParamSpec("source", "enum", "close", choices=_SOURCE_CHOICES),
    ),
    compute=_sma,
))

register(IndicatorSpec(
    slug="ema", name="Exponential Moving Average", category="TREND",
    default_params={"period": 20, "source": "close"},
    outputs=["ema"],
    description="Exponentially weighted moving average (alpha = 2/(n+1)).",
    params=(
        ParamSpec("period", "int", 20, min=2, max=500),
        ParamSpec("source", "enum", "close", choices=_SOURCE_CHOICES),
    ),
    compute=_ema,
))

register(IndicatorSpec(
    slug="rsi", name="Relative Strength Index", category="MOMENTUM",
    default_params={"period": 14, "source": "close"},
    outputs=["rsi"],
    description="Wilder RSI, bounded 0-100. RS = avgGain/avgLoss over N bars.",
    params=(
        ParamSpec("period", "int", 14, min=2, max=100),
        ParamSpec("source", "enum", "close", choices=_SOURCE_CHOICES),
    ),
    compute=_rsi,
))

register(IndicatorSpec(
    slug="macd", name="Moving Average Convergence Divergence", category="TREND",
    default_params={"fast": 12, "slow": 26, "signal": 9, "source": "close"},
    outputs=["macd", "signal", "hist"],
    description="EMA(fast) - EMA(slow); signal = EMA(macd); hist = macd - signal.",
    params=(
        ParamSpec("fast", "int", 12, min=2, max=200),
        ParamSpec("slow", "int", 26, min=2, max=400),
        ParamSpec("signal", "int", 9, min=2, max=200),
        ParamSpec("source", "enum", "close", choices=_SOURCE_CHOICES),
    ),
    compute=_macd,
))

register(IndicatorSpec(
    slug="bbands", name="Bollinger Bands", category="VOLATILITY",
    default_params={"period": 20, "stddev": 2.0, "source": "close"},
    outputs=["upper", "mid", "lower"],
    description="Mid = SMA(N); upper/lower = mid +/- k * rolling stddev(N).",
    params=(
        ParamSpec("period", "int", 20, min=2, max=200),
        ParamSpec("stddev", "float", 2.0, min=0.1, max=6.0),
        ParamSpec("source", "enum", "close", choices=_SOURCE_CHOICES),
    ),
    compute=_bbands,
))

register(IndicatorSpec(
    slug="atr", name="Average True Range", category="VOLATILITY",
    default_params={"period": 14},
    outputs=["atr"],
    description="Wilder-smoothed average of true range; a volatility measure.",
    params=(ParamSpec("period", "int", 14, min=1, max=100),),
    compute=_atr,
))

register(IndicatorSpec(
    slug="vwap", name="Volume Weighted Average Price", category="VOLUME",
    default_params={"anchor": "D"},
    outputs=["vwap"],
    description="Cumulative (typical price * volume) / cumulative volume, "
                "reset each anchor window (default one calendar day).",
    params=(ParamSpec("anchor", "enum", "D", choices=("D", "W", "h")),),
    compute=_vwap,
))

register(IndicatorSpec(
    slug="stoch_rsi", name="Stochastic RSI", category="MOMENTUM",
    default_params={"rsi_period": 14, "stoch_period": 14, "k": 3, "d": 3, "source": "close"},
    outputs=["k", "d"],
    description="Stochastic oscillator applied to RSI; %K and %D lines (0-100).",
    params=(
        ParamSpec("rsi_period", "int", 14, min=2, max=100),
        ParamSpec("stoch_period", "int", 14, min=2, max=100),
        ParamSpec("k", "int", 3, min=1, max=50),
        ParamSpec("d", "int", 3, min=1, max=50),
        ParamSpec("source", "enum", "close", choices=_SOURCE_CHOICES),
    ),
    compute=_stoch_rsi,
))


def list_indicators() -> list[IndicatorSpec]:
    """Return the catalog of supported indicators (stable slug order)."""
    return [REGISTRY[slug] for slug in sorted(REGISTRY)]

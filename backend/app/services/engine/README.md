# Backtesting Engine (`app.services.engine`)

A **framework-free**, deterministic, vectorized backtesting core for the crypto
backtesting platform. Pure functions over pandas/numpy. This package imports
**nothing** from FastAPI, SQLAlchemy, or `app.*` outside itself, so it can be
called from an API handler, a worker queue, a test, or a notebook with no side
effects. It performs no I/O, uses no wall-clock and no RNG — the same inputs
always produce byte-identical output.

Design reference: `docs/04-backtesting-engine.md`.

## Public API

```python
from app.services.engine import (
    run_backtest, validate_strategy, list_indicators,
    BacktestResult, IndicatorSpec, ParamSpec, StrategyValidationError,
)
```

### `run_backtest(candles, strategy, *, initial_capital=10000.0, taker_fee_rate=0.0004, slippage_pct=0.0005) -> BacktestResult`

Runs a single backtest.

- **`candles`** — a `pandas.DataFrame` (see shape below).
- **`strategy`** — the JSON DSL `dict` (doc §4).
- Returns a **`BacktestResult`** dataclass:
  - `trades: list[dict]` — closed round-trips. Keys: `side`, `entry_time`,
    `entry_price`, `exit_time`, `exit_price`, `quantity`, `fees`, `slippage`,
    `pnl`, `pnl_pct`, `exit_reason`, `bar_index`.
    `exit_reason` ∈ `{"signal", "stop_loss", "take_profit", "end_of_data"}`.
  - `equity_curve: list[dict]` — one point per candle: `{"time": <iso8601>, "equity": <float>}`.
  - `metrics: dict` — `total_return` (%), `net_profit` ($), `win_rate` (%),
    `loss_rate` (%), `sharpe_ratio` (annualized, or `None` if undefined),
    `profit_factor` (`None` when there are no losing trades),
    `max_drawdown` (negative %), `average_trade` ($), `num_trades` (int),
    plus a `no_trades` bool flag.

### `validate_strategy(strategy) -> None`

Raises `StrategyValidationError` (a subclass of `EngineError`) with a clear
message on: unknown indicator id, unknown operand type, unknown operator, a
`ref` that does not match a declared indicator instance output or an OHLCV
field, unknown `direction`, or a malformed condition tree. Call it at the API
boundary to fail fast. `run_backtest` also calls it internally.

### `list_indicators() -> list[IndicatorSpec]`

Returns the catalog of the 8 supported indicators for the DB seed and
`GET /api/indicators`. Each `IndicatorSpec` has: `slug`, `name`,
`category` (`TREND|MOMENTUM|VOLATILITY|VOLUME`), `default_params` (dict),
`outputs` (list of output names), `description` (plus engine-internal `params`
and `compute`).

| slug | outputs | category |
|------|---------|----------|
| `sma` | `["sma"]` | TREND |
| `ema` | `["ema"]` | TREND |
| `rsi` | `["rsi"]` | MOMENTUM |
| `macd` | `["macd","signal","hist"]` | TREND |
| `bbands` | `["upper","mid","lower"]` | VOLATILITY |
| `atr` | `["atr"]` | VOLATILITY |
| `vwap` | `["vwap"]` | VOLUME |
| `stoch_rsi` | `["k","d"]` | MOMENTUM |

DSL refs address an output by `"{instance}.{output}"`, e.g. `rsi_14.rsi`,
`macd_1.signal`, `bb_1.upper`.

## Candle DataFrame shape

Required columns: `open`, `high`, `low`, `close`, `volume` (numeric), plus a
timestamp. The timestamp may be either:

- an **`open_time`** column (UTC datetimes), **or**
- a **`DatetimeIndex`** (converted to an `open_time` column internally).

The engine normalizes internally: coerces OHLCV to `float64`, parses
`open_time` as UTC, sorts by time, drops duplicate timestamps (keeping the
last), and resets to a `0..N-1` `RangeIndex`. The input frame is **not**
mutated (it is copied).

## Semantics (doc §5, §8)

- **Lookahead-safe.** A signal formed from bar *t* executes at the **open of
  bar *t+1*** (`mask.shift(1)`). Crossovers compare against the previous bar
  only. Indicators are causal; warm-up `NaN`s never trade.
- **Costs.** Taker fee on both entry and exit (`notional * taker_fee_rate`);
  slippage as an adverse % on the fill (`buy * (1+s)`, `sell * (1-s)`).
- **Stop-loss / take-profit.** Resolved intrabar in a single O(N) scan. A
  signal exit at the bar open takes priority over an intrabar SL/TP on the same
  bar; if a bar gaps through the level, it fills at the bar open (conservative).
- **Position sizing.** `percent_equity` (default), `fixed_amount`,
  `fixed_units`, `fixed_fractional` (needs a stop; falls back to
  `percent_equity`). No implicit leverage.
- **Open position at end** is marked-to-market and force-closed at the last
  close with `exit_reason="end_of_data"`.

## Running the tests

Create the venv and install deps (Windows; PowerShell or bash):

```bash
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install pandas==2.2.3 numpy==2.1.3 pandas-ta==0.4.71b0 pytest
backend/.venv/Scripts/python.exe -m pytest backend/tests/engine -q
```

Tests put `backend/` on `sys.path` (via `tests/engine/conftest.py`) and import
`app.services.engine` as a PEP 420 namespace package, so no `__init__.py` is
needed in `app/` or `app/services/`.

## Indicator backend

Compute path is **pandas-ta** (MIT) for the 7 standard indicators; **VWAP** is
hand-rolled in numpy/pandas (session-anchored, resets each window — no
point-in-time-correct VWAP exists in pandas-ta / TA-Lib). All indicators sit
behind the registry in `indicators.py`, so a TA-Lib backend can be swapped in
per indicator later. See `requirements-engine.txt` for the version note.

## Module layout

| File | Responsibility |
|------|----------------|
| `types.py` | Dataclasses (`IndicatorSpec`, `ParamSpec`, `BacktestResult`) + exceptions |
| `indicators.py` | Indicator registry + compute functions (`list_indicators`) |
| `dsl.py` | `validate_strategy`, `eval_operand`, `eval_node` |
| `metrics.py` | The 9 report metric formulas (crypto Sharpe annualization) |
| `engine.py` | `run_backtest` orchestration + O(N) SL/TP scan |

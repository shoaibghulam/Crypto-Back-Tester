# 04 — Backtesting Engine & Technical Indicators

Design reference for the backtesting subsystem of the Crypto Backtesting Platform.

**Stack:** Python 3.12, FastAPI, pandas, numpy. TA computation via TA-Lib / pandas-ta.
**Engine process (per spec):** 1) Load candles → 2) Apply indicators → 3) Entry rules → 4) Exit rules → 5) Fees & slippage → 6) Statistics → 7) Save results.

> Research current as of July 2026. Library facts (versions, licenses, maintenance) are cited inline; verify licenses before any commercial launch — they change.

---

## Table of Contents

1. [Build vs Buy analysis](#1-build-vs-buy-analysis)
2. [Engine architecture](#2-engine-architecture)
3. [Indicator layer](#3-indicator-layer)
4. [Strategy representation (JSON DSL)](#4-strategy-representation-json-dsl)
5. [Fees, slippage & position sizing](#5-fees-slippage--position-sizing)
6. [Statistics & metrics](#6-statistics--metrics)
7. [Performance & scaling](#7-performance--scaling)
8. [Determinism & correctness](#8-determinism--correctness)

---

## 1. Build vs Buy analysis

The project rules say "prefer battle-tested libraries where they fit." The critical qualifier is **where they fit** — and for a *commercial, multi-tenant SaaS* the fit is governed as much by **software license** as by features. This is the single most important finding of this analysis.

### 1.1 Candidate engines

| Framework | Model | Maintenance (2026) | License | SaaS fit |
|-----------|-------|--------------------|---------|----------|
| **backtesting.py** | Event-driven (bar-by-bar), single asset | Active — v0.6.5 (Jul 2025), Python 3.9+ | **AGPL-3.0** | ❌ Copyleft. AGPL's network clause can obligate you to release your entire server source to users. Hostile to a proprietary SaaS. |
| **vectorbt** (open) | Vectorized (numpy + Numba) | Maintenance-only; new features are PRO-only | **Apache-2.0 + Commons Clause** | ❌ Commons Clause forbids "selling" a product whose value derives substantially from the software. A backtesting SaaS is exactly that. |
| **vectorbt PRO** | Vectorized (numpy + Numba + Rust) | Actively developed, commercial | Proprietary, paid | ⚠️ Viable but per-seat cost, closed source, vendor lock-in. Overkill for retail single-strategy runs. |
| **backtrader** | Event-driven, broker sim, multi-asset | **Effectively unmaintained since ~2018** (occasional fixes; community forks like `backtrader_next` exist) | GPL-3.0 | ❌ Copyleft + stale. |
| **zipline-reloaded** | Event-driven, US-equities-centric (trading calendars, minute bars) | Community-maintained fork of Quantopian zipline | Apache-2.0 | ❌ Equities/calendar model fights a 24/7 crypto product; heavy ingestion pipeline. |

Sources: [backtesting.py alternatives doc](https://github.com/kernc/backtesting.py/blob/master/doc/alternatives.md), [backtesting.py LICENSE (AGPL)](https://github.com/kernc/backtesting.py/blob/master/LICENSE.md), [vectorbt repo/license](https://github.com/polakowo/vectorbt), [vectorbt PRO](https://vectorbt.pro/), [Pineify comparison](https://pineify.app/resources/blog/best-python-backtesting-library-the-complete-guide-for-algorithmic-traders), [Greyhound: vectorbt vs backtrader](https://greyhoundanalytics.com/blog/vectorbt-vs-backtrader/).

### 1.2 TA libraries

| Library | License | Notes |
|---------|---------|-------|
| **TA-Lib** (Python wrapper over C lib) | **BSD** | Fast (C), permissive license, industry-standard reference values. Downside: native build/install friction — ship it via a prebuilt wheel or a Docker base image that already has the C library. All 8 required indicators available. |
| **pandas-ta** | **MIT** | Pure-Python + numpy/Numba, ~130+ indicators, trivial install, DataFrame-native. Can optionally delegate to TA-Lib when present. Actively maintained (`pandas-ta`, plus community `pandas-ta-classic`). |
| Hand-rolled numpy/pandas | n/a | Needed anyway for a couple of indicators (e.g. session-anchored VWAP) and for exact control over point-in-time semantics. |

Sources: [pandas-ta](https://www.pandas-ta.dev/), [pandas-ta PyPI](https://pypi.org/project/pandas-ta/), [Sling Academy: TA-Lib vs pandas-ta](https://www.slingacademy.com/article/comparing-ta-lib-to-pandas-ta-which-one-to-choose/).

### 1.3 Recommendation

**BUY the indicators, BUILD the engine.**

- **Indicators (BUY):** Use **TA-Lib** as the primary compute path (permissive BSD, C-fast, canonical values) with **pandas-ta** as an easy-install fallback / for indicators TA-Lib lacks. Never hand-roll RSI/MACD/etc. from scratch when a BSD/MIT library computes the reference value. This satisfies the "battle-tested libraries" rule with no license conflict.

- **Engine (BUILD):** Write a **thin, custom, vectorized backtesting core** in numpy/pandas (a few hundred lines). Rationale:
  1. **License:** Every mature *free* engine is copyleft (AGPL/GPL) or Commons-Clause-restricted — all incompatible with a proprietary paid SaaS. vectorbt PRO is the only clean "buy" and it is paid + closed. Building our own core sidesteps the entire legal problem.
  2. **Scope fit:** The spec needs a *deliberately constrained* feature set — long/short on a single asset, indicator-condition entry/exit rules from a JSON strategy builder, fees, slippage, and 9 report metrics. That is a small, well-understood engine, not a reason to inherit a large framework's surface area, calendar assumptions, and API.
  3. **Control:** We own point-in-time correctness, the JSON-DSL execution semantics, determinism, and the exact metric formulas — no fighting a framework's abstractions or debugging its lookahead behavior.
  4. **Portability of results:** A custom core produces exactly the trade/equity structures our `reports`, `trades`, and `backtests` tables and the frontend charts expect.

- **Validation strategy:** although the production engine is custom, keep **backtesting.py and/or vectorbt installed in the dev/test environment only** (not shipped, not linked at runtime — avoiding the AGPL/Commons-Clause distribution triggers) purely to **cross-check our engine's numbers** against an independent implementation on a battery of fixtures. This gives us the confidence of a battle-tested engine without the license entanglement in the product.

> **Decision gate:** if the roadmap ("Future Features": live trading, portfolio, marketplace) later demands realistic order-book fills and broker integration, revisit vectorbt PRO (paid license) rather than adopting a copyleft engine.

---

## 2. Engine architecture

### 2.1 Event-driven vs vectorized

| | Event-driven (bar-by-bar loop) | Vectorized (array operations) |
|---|---|---|
| **How** | Iterate candles chronologically; a strategy `next()` sees only data up to the current bar; orders fill on subsequent bars. | Compute indicators and entry/exit boolean masks over the whole series at once with numpy/pandas; derive trades from signal transitions. |
| **Speed** | Slow (Python loop over N bars). | 10–1000× faster; a run over 100k candles is milliseconds. |
| **Lookahead safety** | Structurally hard to peek ahead (you only get past bars) — but easy to write slow code. | Fast, but **easy to introduce lookahead** if you compare a signal at bar *t* against the price at bar *t* instead of the executable price at *t+1*. Requires disciplined shifting. |
| **Realism** | Natural fit for path-dependent logic: trailing stops, partial fills, pyramiding, intrabar stop/limit ordering. | Harder for complex path-dependent order interactions; excellent for signal→position strategies. |
| **Fit for this product** | Simpler mental model, but too slow for parameter sweeps and multi-run dashboards. | Ideal for retail indicator-rule strategies on OHLCV. |

Sources: [Greyhound Analytics](https://greyhoundanalytics.com/blog/vectorbt-vs-backtrader/), [vectorbt features](https://vectorbt.dev/getting-started/features/).

### 2.2 Recommendation: **vectorized core with an explicit `t+1` execution convention**

For retail strategies on OHLCV (indicator threshold/cross rules), a vectorized engine is the right default: fast, cheap to run many timeframes/assets, and simple to reason about. We adopt one discipline that removes vectorization's main hazard:

> **Golden rule:** a signal computed from bar *t* (using only candles ≤ *t*) executes at the **open of bar *t+1***. Implemented as a single `.shift(1)` on the signal/position series. This eliminates lookahead bias by construction (see §8).

We keep a small **stateful post-pass** (a vectorized-then-scan hybrid) for the things pure vectorization does poorly: per-trade stop-loss / take-profit resolution and position accounting. This is a single linear scan over the *signal transition points* (not every bar), so it stays fast while supporting realistic exits.

### 2.3 Data flow through the 7-step process

```
                    ┌─────────────────────────────────────────────────────────┐
 API request        │  BacktestConfig (strategy JSON + asset + timeframe +     │
 POST /api/backtests│  date range + fee/slippage + capital)                    │
                    └───────────────────────────┬─────────────────────────────┘
                                                 │  enqueue (off request thread — §7)
                                                 ▼
 ┌──────────────┐   ┌──────────────┐   ┌───────────────┐   ┌───────────────┐
 │ 1. LOAD      │──▶│ 2. INDICATORS │──▶│ 3. ENTRY RULES│──▶│ 4. EXIT RULES │
 │ candles      │   │ SMA/EMA/RSI...│   │ eval JSON →   │   │ eval JSON →   │
 │ DataFrame    │   │ (TA-Lib) →    │   │ entry mask    │   │ exit mask     │
 │ ohlcv        │   │ new columns   │   │ (bool series) │   │ (bool series) │
 └──────────────┘   └──────────────┘   └───────┬───────┘   └───────┬───────┘
       point-in-time, sorted, dedup            │  combine + shift(1) │
                                               ▼                     ▼
                              ┌──────────────────────────────────────────────┐
                              │  build position series → detect trade opens/  │
                              │  closes → apply SL/TP scan                     │
                              └───────────────────────┬──────────────────────┘
                                                       ▼
 ┌───────────────────┐   ┌───────────────────┐   ┌───────────────────┐
 │ 5. FEES & SLIPPAGE│──▶│ 6. STATISTICS      │──▶│ 7. SAVE RESULTS    │
 │ adjust fill prices│   │ returns, equity,   │   │ backtests / trades │
 │ + per-trade fees  │   │ 9 report metrics   │   │ / reports tables   │
 └───────────────────┘   └───────────────────┘   └───────────────────┘
```

**Module layout (`app/services/backtest/`):**

```
app/services/backtest/
├── loader.py         # step 1: fetch candles → validated OHLCV DataFrame
├── indicators/
│   ├── registry.py   # indicator metadata + factory (drives /api/indicators)
│   └── compute.py    # TA-Lib / pandas-ta wrappers
├── rules.py          # step 3/4: JSON condition tree → boolean masks
├── engine.py         # step 3–5: signals → positions → trades (vectorized + scan)
├── costs.py          # step 5: fees, slippage, position sizing
├── metrics.py        # step 6: the 9 report metrics
└── runner.py         # orchestrates 1→7, persists, returns BacktestResult
```

---

## 3. Indicator layer

### 3.1 Computation of the 8 required indicators

All use **TA-Lib** first (BSD, C-fast) unless noted. `C` = close, `H` = high, `L` = low, `V` = volume.

| Indicator | Formula (concise) | Library call | Params (defaults) |
|-----------|-------------------|--------------|-------------------|
| **SMA** | `SMA_t = mean(C[t-n+1 … t])` | `talib.SMA(C, timeperiod)` | `period=20`, `source=close` |
| **EMA** | `EMA_t = α·C_t + (1-α)·EMA_{t-1}`, `α = 2/(n+1)` | `talib.EMA(C, timeperiod)` | `period=20`, `source=close` |
| **RSI** | `RSI = 100 − 100/(1+RS)`, `RS = avgGain/avgLoss` over *n* (Wilder smoothing) | `talib.RSI(C, timeperiod)` | `period=14` |
| **MACD** | `MACD = EMA_fast − EMA_slow`; `Signal = EMA(MACD, sig)`; `Hist = MACD − Signal` | `talib.MACD(C, fast, slow, signal)` | `fast=12, slow=26, signal=9` |
| **Bollinger Bands** | `Mid = SMA(n)`; `Upper/Lower = Mid ± k·σ(n)` | `talib.BBANDS(C, timeperiod, nbdevup, nbdevdn)` | `period=20, stddev=2.0` |
| **ATR** | `TR = max(H−L, |H−C_prev|, |L−C_prev|)`; `ATR = Wilder-EMA(TR, n)` | `talib.ATR(H, L, C, timeperiod)` | `period=14` |
| **VWAP** | `VWAP = Σ(TP·V)/ΣV`, `TP = (H+L+C)/3`, cumulative **within an anchor window** | **hand-rolled** (see below) | `anchor=session/day` |
| **Stochastic RSI** | `StochRSI = (RSI − minRSI_n)/(maxRSI_n − minRSI_n)`; then `%K = SMA(StochRSI, k)`, `%D = SMA(%K, d)` | `talib.STOCHRSI(C, timeperiod, fastk_period, fastd_period)` | `rsi_period=14, stoch_period=14, k=3, d=3` |

**VWAP note.** TA-Lib has no VWAP. VWAP is only meaningful as a *cumulative* value anchored to a period (a trading day/session); a naive cumulative-over-all-history VWAP is useless for backtests. Compute it grouped by anchor and reset each window:

```python
tp = (df.high + df.low + df.close) / 3
grp = df.index.floor(anchor)          # e.g. "1D"
cum_tpv = (tp * df.volume).groupby(grp).cumsum()
cum_v   = df.volume.groupby(grp).cumsum()
df["vwap"] = cum_tpv / cum_v
```

> All indicators are **causal** (value at *t* uses only candles ≤ *t*). Wilder-smoothed indicators (RSI/ATR) have a warm-up period; the engine treats leading `NaN`s as "no signal" (never trades on a warm-up bar).

### 3.2 Dynamic registration (drives `/api/indicators`)

Register each indicator as declarative metadata so the API can expose *available indicators + their parameters* without code changes on the frontend. This is the contract the Strategy Builder reads to render its forms.

```python
# app/services/backtest/indicators/registry.py
from dataclasses import dataclass, field
from typing import Callable, Literal

@dataclass(frozen=True)
class ParamSpec:
    name: str
    type: Literal["int", "float", "enum"]
    default: float | int | str
    min: float | None = None
    max: float | None = None
    choices: tuple[str, ...] | None = None   # for enum (e.g. source column)

@dataclass(frozen=True)
class IndicatorSpec:
    id: str                      # "rsi"
    label: str                   # "Relative Strength Index"
    params: tuple[ParamSpec, ...]
    outputs: tuple[str, ...]     # ["rsi"] or ["macd","signal","hist"]
    compute: Callable            # (df, **params) -> dict[str, pd.Series]

REGISTRY: dict[str, IndicatorSpec] = {}

def register(spec: IndicatorSpec) -> None:
    REGISTRY[spec.id] = spec

# Example registration
register(IndicatorSpec(
    id="rsi", label="Relative Strength Index",
    params=(ParamSpec("period", "int", 14, min=2, max=100),),
    outputs=("rsi",),
    compute=lambda df, period=14: {"rsi": talib.RSI(df.close, period)},
))
```

`GET /api/indicators` then just serializes `REGISTRY` (Pydantic schema `IndicatorMeta`), so the frontend always knows the full parameter surface, defaults, and validation bounds. Adding an indicator = one `register(...)` call; the API and the Strategy Builder pick it up automatically.

**Output naming.** Each computed output becomes a DataFrame column addressable by the strategy DSL, keyed by instance so the same indicator can appear twice with different params:

```
rsi(period=14).rsi
ema(period=50).ema
macd(12,26,9).macd  /  .signal  /  .hist
bbands(20,2).upper / .mid / .lower
```

---

## 4. Strategy representation (JSON DSL)

Entry/exit rules are modeled as a small, declarative **condition tree** so the frontend Strategy Builder can construct them visually and the engine can execute them deterministically. No user code is ever executed (security: no `eval`, no arbitrary Python).

### 4.1 Schema

A `Strategy` has an ordered list of indicator instances plus `entry` and `exit` condition trees. A condition tree is either:

- a **logical node** `{ "op": "and" | "or", "conditions": [ ... ] }`, or
- a **comparison node** `{ "left": <operand>, "op": "<|>|<=|>=|crosses_above|crosses_below", "right": <operand> }`

An **operand** is one of:
- `{ "type": "indicator", "ref": "rsi_14.rsi" }` — a registered indicator output
- `{ "type": "price", "field": "close" }` — an OHLCV field
- `{ "type": "value", "value": 30 }` — a constant

### 4.2 Concrete example — "RSI < 30 buy, RSI > 70 sell"

```json
{
  "name": "RSI Mean Reversion",
  "asset": "BTCUSDT",
  "timeframe": "1h",
  "direction": "long_only",
  "indicators": [
    { "id": "rsi", "instance": "rsi_14", "params": { "period": 14 } }
  ],
  "entry": {
    "op": "and",
    "conditions": [
      {
        "left":  { "type": "indicator", "ref": "rsi_14.rsi" },
        "op":    "<",
        "right": { "type": "value", "value": 30 }
      }
    ]
  },
  "exit": {
    "op": "or",
    "conditions": [
      {
        "left":  { "type": "indicator", "ref": "rsi_14.rsi" },
        "op":    ">",
        "right": { "type": "value", "value": 70 }
      }
    ]
  },
  "risk": {
    "position_sizing": { "type": "percent_equity", "value": 100 },
    "stop_loss_pct": 5.0,
    "take_profit_pct": null
  }
}
```

A crossover example (`crosses_above` handles the golden-cross case without lookahead):

```json
{
  "left":  { "type": "indicator", "ref": "ema_50.ema" },
  "op":    "crosses_above",
  "right": { "type": "indicator", "ref": "ema_200.ema" }
}
```

### 4.3 How the engine interprets it

```python
def eval_operand(op, df):
    if op["type"] == "indicator": return df[op["ref"]]
    if op["type"] == "price":     return df[op["field"]]
    if op["type"] == "value":     return op["value"]        # scalar broadcast

def eval_node(node, df):                       # returns a boolean Series
    if "op" in node and node["op"] in ("and", "or"):
        subs = [eval_node(c, df) for c in node["conditions"]]
        combined = subs[0]
        for s in subs[1:]:
            combined = combined & s if node["op"] == "and" else combined | s
        return combined
    l, r = eval_operand(node["left"], df), eval_operand(node["right"], df)
    match node["op"]:
        case "<":  return l <  r
        case ">":  return l >  r
        case "<=": return l <= r
        case ">=": return l >= r
        case "crosses_above": return (l > r) & (l.shift(1) <= r.shift(1))
        case "crosses_below": return (l < r) & (l.shift(1) >= r.shift(1))
```

- `entry_mask = eval_node(strategy.entry, df)` and `exit_mask = eval_node(strategy.exit, df)` produce two boolean Series over all bars.
- Positions are derived by walking entry→exit transitions (long when in-position), then **`position = position.shift(1)`** so every signal executes on the next bar's open (§8).
- Validation: a Pydantic model rejects unknown `ref`s (must match a declared indicator instance or OHLCV field), unknown operators, and malformed trees *before* execution — fail fast at the API boundary.

This same JSON is what the frontend Strategy Builder emits, what gets stored in the `strategies` table, and what the engine consumes — one representation end to end.

---

## 5. Fees, slippage & position sizing

Realistic cost modeling is what separates a toy backtest from a credible one. All costs are applied at fill time (step 5), on the `t+1` execution price.

### 5.1 Fees (maker/taker)

Crypto exchanges charge percentage fees per fill, differing by whether you add liquidity (maker) or take it (taker). Market-order strategies (the default for indicator-rule bots) pay the **taker** fee on both entry and exit.

```
fee_entry = notional_entry * taker_fee_rate
fee_exit  = notional_exit  * taker_fee_rate
```

Defaults (Binance spot reference): `taker = 0.10%` (0.001), `maker = 0.10%`. Expose both as config; a limit-order strategy can be modeled with the maker rate. Round-trip cost of a 100%-equity trade is therefore ~0.2% — material for high-frequency strategies and always shown in the report.

### 5.2 Slippage

Model as a percentage adverse move on the fill price (simple, robust, exchange-agnostic — order-book depth modeling is out of scope for retail OHLCV backtests):

```
buy  fill  = exec_price * (1 + slippage_pct)
sell fill  = exec_price * (1 - slippage_pct)
```

Default `slippage_pct = 0.05%` (0.0005). `exec_price` is the **open of bar t+1** for signal-based entries/exits. For stop-loss/take-profit, fill at the stop/target price (optionally plus slippage), resolved in the scan pass; if a bar gaps through the stop, fill at the bar open (conservative).

### 5.3 Position sizing

| Mode | Definition |
|------|------------|
| `percent_equity` (default) | `qty = (equity * pct/100) / fill_price`. Compounds as equity grows. |
| `fixed_fractional` | Risk a fixed % of equity per trade, sized off the stop distance: `qty = (equity * risk_pct) / (entry − stop)`. |
| `fixed_amount` | `qty = fixed_cash / fill_price`. |
| `fixed_units` | `qty = constant`. |

Guard rails: reject sizes that exceed available equity (no implicit leverage unless a `leverage` field is set); allow fractional crypto quantities; never allow negative equity — a stop-out closes the position.

---

## 6. Statistics & metrics

Let `equity_t` be the mark-to-market account value per bar, `r_t = equity_t/equity_{t-1} − 1` the per-bar returns, and trades be closed round-trips with realized PnL net of fees & slippage.

### 6.1 The 9 report metrics

| Metric | Formula |
|--------|---------|
| **Total Return** | `(equity_final − equity_initial) / equity_initial * 100%` |
| **Net Profit** | `equity_final − equity_initial` (absolute, after all fees & slippage) |
| **Number of Trades** | count of closed round-trip trades `N` |
| **Win Rate** | `wins / N * 100%`, where `wins = #{trades with pnl > 0}` |
| **Loss Rate** | `losses / N * 100%` (`= 100% − win rate − break-even%`) |
| **Average Trade** | `mean(trade_pnl)` — expectancy per trade (report both $ and %) |
| **Profit Factor** | `Σ(winning pnl) / |Σ(losing pnl)|`. `∞` if no losers; report `N/A`/cap when `losses = 0`. |
| **Maximum Drawdown** | `max over t of (peak_t − equity_t)/peak_t`, `peak_t = max(equity_{0…t})` → report as negative %. |
| **Sharpe Ratio** | annualized, see §6.2 |

### 6.2 Sharpe ratio — crypto specifics

Crypto trades **24/7**, so annualization uses **365 days**, not the equities 252. The annualization factor depends on the candle timeframe (bars per year):

```
periods_per_year = 365 * bars_per_day
  1m → 365*1440    5m → 365*288    15m → 365*96
  1h → 365*24      4h → 365*6      1d  → 365
```

Compute Sharpe on per-bar returns, subtracting the per-bar risk-free rate, then annualize:

```
rf_per_bar = (1 + rf_annual) ** (1 / periods_per_year) - 1        # rf_annual default 0.0
excess     = r_t - rf_per_bar
Sharpe     = (mean(excess) / std(excess, ddof=1)) * sqrt(periods_per_year)
```

Notes:
- Default `rf_annual = 0` is common and defensible for crypto (no obvious risk-free instrument); expose it as config so users can plug in a T-bill rate.
- `std` uses sample stddev (`ddof=1`). If `std == 0` (no variance) → Sharpe is `N/A`.
- Crypto volatility is 3–5× equities, which structurally compresses Sharpe; a Sharpe > 1 is a reasonable viability bar. (Consider also surfacing **Sortino** and **Calmar** later — they downweight upside vol / relate return to max drawdown.)

Sources: [walletfinder: Sharpe for crypto](https://www.walletfinder.ai/blog/sharpe-ratio-for-crypto-traders), [Altrady: Sharpe/Sortino crypto](https://www.altrady.com/blog/risk-management/sharpe-ratio-sortino-ratio-crypto), [XBTO: Sharpe/Sortino/Calmar](https://www.xbto.com/resources/sharpe-sortino-and-calmar-a-practical-guide-to-risk-adjusted-return-metrics-for-crypto-investors).

### 6.3 Edge cases

- **Zero trades:** return all-zero metrics with a `no_trades` flag rather than dividing by zero.
- **Open position at end of range:** mark-to-market at the last close so equity is complete; flag the final trade as `still_open` and optionally exclude it from win/loss stats.
- **Profit factor / win rate** are computed over *closed* trades only.

---

## 7. Performance & scaling

### 7.1 Vectorization

Indicators and rule masks are computed over the whole series with numpy/pandas/TA-Lib — no Python-level per-bar loop. The only linear scan is the SL/TP resolution pass over trade windows, which is O(N) and cheap. A single backtest over 100k candles runs in **milliseconds to low tens of ms**. For reference, fully vectorized engines fill ~1M orders in ~70–100ms ([vectorbt features](https://vectorbt.dev/getting-started/features/)).

- Prefer numpy array ops and boolean masks over `DataFrame.apply` / `iterrows`.
- Keep OHLCV as `float64` numpy-backed columns; index by timestamp for VWAP anchoring.

### 7.2 Large datasets

- **Bounded queries:** always constrain by `(asset, timeframe, start, end)` with a DB index on `(asset_id, timeframe, timestamp)`; never `SELECT *` the full `historical_prices` table.
- **Chunked ingestion**, but backtests run on a contiguous slice loaded into memory. A year of 1m candles ≈ 525k rows — a few tens of MB, comfortably in RAM.
- Load only the OHLCV columns needed; consider `pyarrow`/Parquet or a columnar cache for hot ranges.

### 7.3 Run off the request thread (CPU-bound)

Backtesting is **CPU-bound number crunching**, not IO-bound. Running it inline in a FastAPI `async def` handler would **block the event loop** and starve all other requests — the cardinal FastAPI sin.

- **Short/interactive runs:** offload to a threadpool/process — `await run_in_threadpool(run_backtest, cfg)` (or `loop.run_in_executor` with a `ProcessPoolExecutor` to escape the GIL for heavy numpy work). Keeps the endpoint responsive.
- **Long runs / parameter sweeps / fairness across tenants:** enqueue to a **worker queue** (Celery / RQ / Arq + Redis). The API returns `202 Accepted` with a `backtest_id`; the client polls `GET /api/backtests/{id}` or subscribes via WebSocket for status/results. This is the scalable pattern and matches the async, multi-tenant SaaS shape.
- **Rate-limit** backtest submissions per user (also a spec security requirement) to prevent CPU exhaustion / abuse.

### 7.4 Caching

- **Candle cache:** cache the loaded OHLCV slice per `(asset, timeframe, range)` (Redis/in-process LRU) — many strategies re-run on the same window.
- **Indicator cache:** indicator outputs are a pure function of `(candle-slice-hash, indicator_id, params)`. Cache them keyed by that hash so re-running a tweaked strategy (same RSI, different threshold) skips recompute. This is the highest-value cache for the Strategy Builder's iterate-and-rerun loop.
- **Result cache:** identical `BacktestConfig` (same strategy JSON + range + costs) is deterministic (§8) → cache the whole result keyed by a config hash. Idempotent re-submits return instantly.

---

## 8. Determinism & correctness

### 8.1 Avoiding lookahead bias (the #1 backtest killer)

Lookahead bias = using information not available at decision time, which produces fraudulently good results. Our defenses:

1. **`t+1` execution convention.** Signals from bar *t* execute at bar *t+1* open: `position = position.shift(1)`. A single, auditable line enforces "no acting on the bar you're still forming."
2. **Causal indicators only.** Every indicator uses only candles ≤ *t* (no centered moving averages, no future-referencing transforms). Warm-up `NaN`s never generate trades.
3. **Crossover via shifted compare.** `crosses_above` compares `(l>r) & (l.shift(1)<=r.shift(1))` — the transition is detected using the *previous* bar, never a future one.
4. **No full-series normalization** (e.g. min-max scaling an indicator over the whole dataset leaks the future into the past). If normalization is ever needed, it must be rolling/expanding.
5. **Point-in-time data.** Candles are immutable and timestamped; no survivorship/restatement. Load strictly within `[start, end]`.

Sources: [Look-ahead bias in backtests (M. Harris)](https://mikeharrisny.medium.com/look-ahead-bias-in-backtests-and-how-to-detect-it-ad5e42d97879), [Freqtrade lookahead analysis](https://www.freqtrade.io/en/stable/lookahead-analysis/).

### 8.2 Determinism

- No wall-clock, no RNG in the engine path. Same `BacktestConfig` + same candle data → **byte-identical results** (enables the result cache in §7.4 and reproducible reports).
- Pin library versions (TA-Lib, pandas-ta, numpy, pandas) — indicator numerics can drift subtly across major versions. Record the engine + library versions in the `backtests` row for auditability.
- Fixed float dtype (`float64`) throughout; define rounding only at the display layer, not mid-computation.

### 8.3 Testing the engine against known results

- **Golden fixtures:** hand-computed tiny series (5–20 candles) with known SMA/EMA/RSI/etc. values → unit-test each indicator against expected numbers (AAA style; project rule = 80% coverage).
- **Cross-validation:** in dev/test only, run the same strategy through **backtesting.py / vectorbt** and assert our metrics match within tolerance (see §1.3). Independent implementation = strong correctness signal.
- **Lookahead probe:** shift all signals forward by one extra bar and confirm results *worsen* (if they don't, you had lookahead). Also run the strategy on reversed/random data and confirm no positive edge appears.
- **Property tests:** `loss_rate + win_rate + breakeven_rate == 100%`; `net_profit` sign consistent with `total_return`; equity curve monotonic w.r.t. cumulative trade PnL; max drawdown ∈ [0, 100%].
- **Fee/slippage sanity:** a zero-fee, zero-slippage buy-and-hold must equal `(close_end/close_start − 1)`; adding fees must strictly reduce net profit.

---

## Summary of key decisions

- **Vectorized numpy/pandas core** with a `t+1` open execution convention plus a small O(N) SL/TP scan pass — fast, lookahead-safe, and a good fit for retail indicator-rule strategies.
- **Indicators = BUY** (TA-Lib BSD primary, pandas-ta MIT fallback); **Engine = BUILD** (thin custom core).
- **JSON condition-tree DSL** shared end-to-end (Strategy Builder → `strategies` table → engine), interpreted with no `eval` and validated by Pydantic at the boundary.
- **Runs off the request thread** (threadpool for short runs, Redis-backed worker queue for long/sweeps) because backtesting is CPU-bound; indicator/result caching keyed by config hash.
- **Crypto-correct metrics:** Sharpe annualized with **365-day** factor scaled by timeframe, configurable risk-free rate (default 0); precise formulas for all 9 report metrics with explicit zero-division/open-trade handling.
- **Correctness** enforced by causal indicators, `.shift(1)` execution, golden-value unit tests, and cross-validation against backtesting.py/vectorbt in dev only.

### Build-vs-buy rationale (the headline)

Every mature *free* Python backtesting engine is a **license trap for a commercial SaaS**: backtesting.py is **AGPL-3.0** (network copyleft), backtrader is **GPL-3.0** and effectively unmaintained since ~2018, and vectorbt (open) ships **Apache-2.0 + Commons Clause** which forbids selling a product that is substantially the software. The only clean "buy" is **vectorbt PRO** (paid, proprietary). Since the required engine is small and well-scoped, we **build a custom vectorized core** to avoid the licensing entanglement entirely, while **buying the indicators** from permissively licensed TA-Lib (BSD) and pandas-ta (MIT) — satisfying the "prefer battle-tested libraries where they fit" rule exactly where it fits, and keeping backtesting.py/vectorbt as dev-only cross-check oracles.

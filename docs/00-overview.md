# Crypto Backtesting Platform — Architecture & Research Overview

> Web-based platform where traders test strategies against historical crypto market data without risking real money. This folder is the research + design reference produced before implementation. Each linked doc is a self-contained deep dive; this file is the map and the record of cross-cutting decisions.

**Source spec:** [`../Crypto_Backtesting_Platform_Technical_Specification.txt`](../Crypto_Backtesting_Platform_Technical_Specification.txt)
**Status:** Research complete · pre-implementation
**Last updated:** 2026-07-07

---

## Document index

| # | Document | What it covers |
|---|----------|----------------|
| 01 | [Backend Architecture](01-backend-architecture.md) | FastAPI clean-architecture layering, `app/` folder tree, app factory + lifespan, async/sync boundary, config/secrets, CORS/rate-limit/headers, error handling, Docker/Uvicorn/Nginx topology, pytest strategy |
| 02 | [API Design](02-api-design.md) | Full endpoint tables for all 7 groups, dual-token JWT with rotation, Pydantic v2 schema pattern, response envelope + pagination, async backtest job lifecycle, error taxonomy, worked JSON examples |
| 03 | [Frontend Screens](03-frontend-screens.md) | Next.js App Router route groups, `src/` tree, per-screen specs, charting library recommendation, Axios+TanStack Query data layer, client auth/refresh flow, dark-luxury design system |
| 04 | [Backtesting Engine](04-backtesting-engine.md) | Build-vs-buy analysis, vectorized engine architecture, 8 indicators, JSON strategy DSL, fees/slippage, exact metric formulas, CPU-bound execution model, lookahead-bias safety |
| 05 | [Data & Database](05-data-and-database.md) | Full relational schema (9 tables) + ER diagram, SQLAlchemy 2.0 conventions, OHLCV time-series design, SQLite→Postgres migration, ccxt market-data ingestion, indexing/query patterns |

Read order for a newcomer: **00 → 04 → 05 → 02 → 01 → 03** (understand what the engine does and what data it needs, then how the API and app expose it).

---

## System at a glance

```
┌──────────────────────────────────────────────────────────────────┐
│  Browser (Next.js on Vercel)                                       │
│  App Router · TanStack Query · Axios(JWT) · lightweight-charts     │
└───────────────┬────────────────────────────────────────────────────┘
                │  HTTPS  (JSON, {success,data,error,meta} envelope)
┌───────────────▼────────────────────────────────────────────────────┐
│  Nginx (TLS termination, reverse proxy, --proxy-headers)            │
└───────────────┬────────────────────────────────────────────────────┘
                │
┌───────────────▼────────────────────────────────────────────────────┐
│  FastAPI + Uvicorn  (Docker)                                        │
│  api/ (routers) → services/ (business logic) → models/ (SQLAlchemy) │
│  core/ (config, security)   database/ (session)   utils/            │
│                                                                     │
│  Backtests are CPU-bound → NOT run on the event loop:               │
│      MVP: run_in_threadpool                                         │
│      Prod: 202 Accepted + poll → Celery process workers             │
│                                                                     │
│  services/engine/  ── framework-free pure core (candles,strategy)→result
└──────┬───────────────────────────────────┬─────────────────────────┘
       │                                    │
┌──────▼─────────┐                 ┌────────▼──────────┐
│  Database       │                 │  Market data      │
│  SQLite (dev)   │                 │  ingestion (ccxt) │
│  Postgres (prod)│◄────OHLCV───────│  Binance/Bybit/OKX│
│  +TimescaleDB?  │                 │  backfill + cron  │
└─────────────────┘                 └───────────────────┘
```

---

## Confirmed tech stack

| Layer | Choice | Notes |
|-------|--------|-------|
| Frontend framework | **Next.js (App Router) + TypeScript** | Route groups: `(marketing)` public, `(auth)`, `(app)` authenticated, `/admin` role-gated |
| Styling | **Tailwind CSS** | OKLCH design tokens shared with chart theme; dark-luxury trading direction |
| Server state | **TanStack Query v5** | Query-key factory; polls backtest status every 2s until terminal |
| Forms | **React Hook Form + Zod** | |
| HTTP client | **Axios** | In-memory access token + refresh-on-401 interceptor |
| Candlestick / equity / drawdown charts | **TradingView lightweight-charts v5** | ~35kB, canvas-fast, native markers + panes; `dynamic()`-imported |
| Categorical report charts | **Recharts** | Monthly returns, win/loss bars |
| Backend framework | **FastAPI + Uvicorn** | App factory + `lifespan`; layered clean architecture |
| Validation | **Pydantic v2** | Create/Update/Read/InDB schemas; discriminated unions for strategy rules |
| Auth | **Dual-token JWT** | 15-min access (Bearer) + 7-day refresh (HttpOnly cookie, rotation + reuse detection). **PyJWT** + **pwdlib/Argon2id** (current guidance over python-jose + passlib/bcrypt) |
| ORM / migrations | **SQLAlchemy 2.0 + Alembic** | `Mapped[]`/`mapped_column`; single portable migration history |
| Database | **SQLite (dev) → PostgreSQL (prod)** | TimescaleDB recommended at scale for `historical_prices` |
| Backtest engine | **Custom vectorized core (numpy/pandas)** | See build-vs-buy below |
| Indicators | **TA-Lib (BSD, primary) + pandas-ta (MIT, fallback)** | |
| Market data | **ccxt** (unified async `fetch_ohlcv`) | Backfill + incremental cron, idempotent upsert |
| Async jobs (prod) | **Celery** (process workers) | Sidesteps GIL for real parallelism on CPU-bound runs |
| Deploy | Frontend **Vercel** · Backend **Docker** · **Nginx** reverse proxy | |

---

## Cross-cutting decisions (the load-bearing ones)

These span multiple docs — record them here so they don't drift.

1. **The async/sync boundary is the platform's defining constraint.** The web layer is async (I/O-bound DB + HTTP), but the backtesting engine is CPU-bound and must never run on the request event loop. Phased: `run_in_threadpool` for MVP → `202 Accepted` + client poll backed by **Celery process workers** for production. This decision shapes the [API job lifecycle](02-api-design.md) *and* the [engine execution model](04-backtesting-engine.md).

2. **The engine core is framework-free.** `services/engine/` is a pure `(candles, strategy) → result` package with no FastAPI or SQLAlchemy imports, so the identical function runs under a threadpool or a Celery worker unchanged and can be unit-tested against known values with no HTTP stack. ([01](01-backend-architecture.md), [04](04-backtesting-engine.md))

3. **Build the engine, buy the indicators.** Every mature *free* Python backtest engine is a commercial-license trap (backtesting.py = AGPL-3.0, backtrader = GPL-3.0 + unmaintained, open-source vectorbt = Apache-2.0 **+ Commons Clause**). The engine we need is small and well-scoped, so build a thin custom vectorized core and pull indicators from permissively-licensed **TA-Lib (BSD)** + **pandas-ta (MIT)**. Keep the copyleft libs as dev-only cross-check oracles. ⚠️ *Re-verify these licenses before commercial launch — they change.* ([04](04-backtesting-engine.md))

4. **A strategy is JSON, end to end.** Entry/exit rules are a JSON condition-tree DSL that the frontend [Strategy Builder](03-frontend-screens.md) constructs, Pydantic validates at the API boundary (discriminated union on indicator tag, no `eval`), and the engine interprets. The `indicators` catalog is declarative metadata that dynamically drives both `/api/indicators` and the builder UI. ([02](02-api-design.md), [03](03-frontend-screens.md), [04](04-backtesting-engine.md))

5. **`historical_prices` is the whole data story.** Composite PK `(asset_id, timeframe, open_time)` doubles as uniqueness key and serves the hot range-scan path; it's the dominant table (~677k rows/asset/year). Prod uses Postgres range partitioning; TimescaleDB recommended at scale (hypertables + continuous aggregates could let us store 1m only and derive higher timeframes). ([05](05-data-and-database.md))

6. **Consistent contracts.** One `{success, data, error, meta}` envelope on every response (pagination under `meta.pagination`), one domain-error hierarchy mapped to stable `error.code`s and centralized exception handlers, request-id correlation, no stack-trace leaks. ([01](01-backend-architecture.md), [02](02-api-design.md))

7. **Lookahead-bias safety is a correctness requirement, not a nicety.** Explicit `t+1` open execution (`position.shift(1)`) plus point-in-time indicator computation; the engine is tested against known-good reference results. ([04](04-backtesting-engine.md))

---

## Backtest lifecycle (the critical path)

Ties the API, engine, and data docs together:

```
1. User builds strategy (JSON DSL) in Strategy Builder        [frontend 03]
2. POST /api/v1/backtests  → validates config, returns 202 + job id (status=queued)   [api 02]
3. Job enqueued → Celery worker picks it up                   [backend 01]
4. Engine: load candles (indexed range scan) → apply indicators
   → entry rules → exit rules → fees/slippage → statistics    [engine 04, data 05]
5. Trades + computed metrics persisted (trades, reports)      [data 05]
6. Client polls GET /api/v1/backtests/{id}/status (2s)        [frontend 03, api 02]
7. On completed → GET /results; render candlesticks+markers,
   equity curve, drawdown, metrics cards; export PDF/CSV/JSON [frontend 03, api 02]
```

---

## Suggested build phases

The docs describe the target architecture; this is a pragmatic path to it.

- **Phase 0 — Foundations:** repo scaffolding (backend `app/` tree + frontend `src/` tree), settings/config, DB engine/session, Alembic baseline, CI. ([01](01-backend-architecture.md), [05](05-data-and-database.md))
- **Phase 1 — Auth + data spine:** dual-token JWT, users/subscriptions, ccxt backfill for a few assets/timeframes into `historical_prices`. ([02](02-api-design.md), [05](05-data-and-database.md))
- **Phase 2 — Engine MVP:** framework-free vectorized core with the 8 indicators + metrics, run via `run_in_threadpool`, tested against reference values. ([04](04-backtesting-engine.md))
- **Phase 3 — Strategies + backtests API:** JSON strategy CRUD, backtest job endpoints (202 + poll), trades/reports persistence. ([02](02-api-design.md))
- **Phase 4 — Frontend:** dashboard, strategy builder, backtest run + progress, charts (lightweight-charts), reports + export. ([03](03-frontend-screens.md))
- **Phase 5 — Productionize:** Celery workers, Postgres migration, Nginx/Docker deploy, rate limiting, incremental data cron, admin panel, billing. ([01](01-backend-architecture.md), [05](05-data-and-database.md))

---

## Open questions & risks to resolve before/early in build

- **Engine license re-verification** — confirm TA-Lib/pandas-ta licenses and the AGPL/Commons-Clause status of the reference libs at build time (flagged in [04](04-backtesting-engine.md)).
- **TA-Lib install friction** — TA-Lib has a C dependency; decide whether the Docker image builds it, uses a wheel, or whether pandas-ta alone is enough for the MVP.
- **Market-data volume & retention** — 1m candles dominate storage; decide retention window, how many assets/timeframes ship in the MVP, and whether TimescaleDB is in scope for prod v1 or deferred.
- **Job queue scope** — Celery + Redis is real infra; confirm it's worth it for v1 vs. staying on threadpool longer.
- **Billing/subscriptions** — spec lists `subscriptions` + a Billing page but no payment provider; needs a product decision (Stripe?) before Phase 5.
- **Exchange data licensing/terms** — confirm Binance/Bybit/OKX terms permit storing and serving historical OHLCV in a commercial product.
- **Timezone discipline** — everything stored UTC / timezone-aware; watch the SQLite↔Postgres datetime differences called out in [05](05-data-and-database.md).

---

## How this research was produced

Five parallel research agents each owned one domain (backend, API, frontend, engine, data), confirmed current 2025/2026 best practices via web + library-docs research, and wrote a self-contained reference. Sources are cited at the bottom of each domain doc. This overview records the decisions that cross domain boundaries.

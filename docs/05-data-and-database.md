# 05 — Data Layer, Database Schema & Market Data Ingestion

**Crypto Backtesting Platform — Technical Reference**
Stack: Python 3.12+ · SQLAlchemy 2.0 (async) · Alembic · SQLite (dev) → PostgreSQL (prod) · ccxt for exchange data
Last reviewed against current (2025/2026) SQLAlchemy 2.0/2.1, Alembic 1.18.x, and ccxt best practices.

---

## Table of Contents

1. [Scope & Design Principles](#1-scope--design-principles)
2. [Entity-Relationship Model](#2-entity-relationship-model)
3. [Complete Relational Schema (per-table)](#3-complete-relational-schema)
4. [SQLAlchemy 2.0 Modeling Conventions](#4-sqlalchemy-20-modeling-conventions)
5. [`historical_prices` — Time-Series OHLCV at Scale](#5-historical_prices--time-series-ohlcv-at-scale)
6. [SQLite → PostgreSQL Migration Path (Alembic)](#6-sqlite--postgresql-migration-path-alembic)
7. [Market Data Ingestion with ccxt](#7-market-data-ingestion-with-ccxt)
8. [Strategy, Backtest, Trade & Report Storage](#8-strategy-backtest-trade--report-storage)
9. [Indexing & Hot-Path Query Patterns](#9-indexing--hot-path-query-patterns)
10. [Storage Sizing & Retention](#10-storage-sizing--retention)
11. [References](#11-references)

---

## 1. Scope & Design Principles

This document defines the **persistence layer** for the platform: the relational schema, the SQLAlchemy 2.0 ORM conventions, the dev→prod migration story, and how market (OHLCV) data is ingested and fed to the backtesting engine.

Guiding principles:

- **Portable-by-default schema.** Everything must run on SQLite (dev/test) and PostgreSQL (prod) from the *same* Alembic migration history. We avoid dialect-specific DDL in models and confine dialect specialization to a small `TypeDecorator`/`variant` layer.
- **Normalize the relational core, JSON the flexible edges.** User/subscription/backtest/trade relationships are strictly normalized. Strategy *rules* and backtest *metrics* — which evolve constantly and are read/written as whole documents — live in JSON columns.
- **The time-series table is a first-class scaling concern.** `historical_prices` will be 2–4 orders of magnitude larger than every other table combined. It gets a dedicated design (composite PK, upsert ingestion, PostgreSQL partitioning / optional TimescaleDB).
- **Immutability where it matters.** Candles and executed trades are append-only facts; we never mutate a stored candle in place (we upsert on conflict). Backtest results are written once per run.
- **Async everywhere.** FastAPI is async; we use `asyncpg` (prod) and `aiosqlite` (dev) with `async_sessionmaker`.

---

## 2. Entity-Relationship Model

### 2.1 Relationship summary

| Parent | Child | Cardinality | FK on child | On delete |
|--------|-------|-------------|-------------|-----------|
| `users` | `subscriptions` | 1 → 0..N | `subscriptions.user_id` | CASCADE |
| `users` | `strategies` | 1 → 0..N | `strategies.user_id` | CASCADE |
| `users` | `backtests` | 1 → 0..N | `backtests.user_id` | CASCADE |
| `strategies` | `backtests` | 1 → 0..N | `backtests.strategy_id` | RESTRICT |
| `assets` | `historical_prices` | 1 → 0..N | `historical_prices.asset_id` | CASCADE |
| `assets` | `backtests` | 1 → 0..N | `backtests.asset_id` | RESTRICT |
| `backtests` | `trades` | 1 → 0..N | `trades.backtest_id` | CASCADE |
| `backtests` | `reports` | 1 → 0..1 | `reports.backtest_id` (UNIQUE) | CASCADE |
| `indicators` | `strategies` | N ↔ N (via strategy JSON refs, see §8) | — | — |

`indicators` is a **reference/catalog table** (SMA, EMA, RSI, MACD, Bollinger, ATR, VWAP, StochRSI + their default params). Strategies reference indicators by slug inside their JSON `rules` document rather than through a junction table, because indicator usage is parameterized per-strategy (period, source, thresholds) and is naturally document-shaped. A `strategy_indicators` junction table is documented as an optional normalization if per-indicator analytics are later required.

### 2.2 Mermaid ER diagram

```mermaid
erDiagram
    users ||--o{ subscriptions   : has
    users ||--o{ strategies       : owns
    users ||--o{ backtests        : runs
    strategies ||--o{ backtests   : configures
    assets ||--o{ historical_prices : "priced by"
    assets ||--o{ backtests        : "tested on"
    backtests ||--o{ trades        : produces
    backtests ||--o| reports       : summarizes
    indicators }o..o{ strategies    : "referenced in rules (JSON)"

    users {
        int id PK
        string email UK
        string hashed_password
        string full_name
        enum role
        bool is_active
        bool is_verified
        datetime created_at
        datetime updated_at
    }
    subscriptions {
        int id PK
        int user_id FK
        enum plan
        enum status
        string external_customer_id
        string external_subscription_id
        datetime current_period_start
        datetime current_period_end
        bool cancel_at_period_end
        datetime created_at
        datetime updated_at
    }
    strategies {
        int id PK
        int user_id FK
        string name
        string description
        json rules
        enum status
        int version
        bool is_public
        datetime created_at
        datetime updated_at
    }
    indicators {
        int id PK
        string slug UK
        string name
        enum category
        json default_params
        string description
    }
    assets {
        int id PK
        string symbol
        string base_asset
        string quote_asset
        enum exchange
        bool is_active
        datetime created_at
    }
    historical_prices {
        int asset_id PK,FK
        enum timeframe PK
        datetime open_time PK
        numeric open
        numeric high
        numeric low
        numeric close
        numeric volume
        datetime close_time
        numeric quote_volume
        int trades_count
    }
    backtests {
        int id PK
        int user_id FK
        int strategy_id FK
        int asset_id FK
        enum timeframe
        datetime start_date
        datetime end_date
        numeric initial_capital
        json config
        enum status
        string error_message
        datetime started_at
        datetime finished_at
        datetime created_at
    }
    trades {
        int id PK
        int backtest_id FK
        enum side
        datetime entry_time
        numeric entry_price
        datetime exit_time
        numeric exit_price
        numeric quantity
        numeric fees
        numeric slippage
        numeric pnl
        numeric pnl_pct
        string exit_reason
        int bar_index
    }
    reports {
        int id PK
        int backtest_id FK,UK
        json metrics
        numeric total_return
        numeric sharpe_ratio
        numeric max_drawdown
        numeric win_rate
        numeric profit_factor
        int num_trades
        json equity_curve
        string export_pdf_path
        string export_csv_path
        string export_json_path
        datetime created_at
    }
```

---

## 3. Complete Relational Schema

Conventions used below:
- **Type** is the logical SQLAlchemy type. Dialect mapping (SQLite ↔ PostgreSQL) is in §4.4 and §6.
- All tables include `created_at`; mutable tables also include `updated_at` (see `TimestampMixin`, §4.2).
- Monetary/price values use `Numeric(precision, scale)` (see §4.4 — never `Float` for money).
- Timestamps are **timezone-aware UTC** (`DateTime(timezone=True)`).

### 3.1 `users`

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | Integer / BigInteger | PK, autoincrement | Surrogate key |
| `email` | String(320) | NOT NULL, **UNIQUE** | Login identity; 320 = RFC max |
| `hashed_password` | String(255) | NOT NULL | bcrypt/argon2 hash — never plaintext |
| `full_name` | String(120) | NULL | |
| `role` | Enum(`UserRole`) | NOT NULL, default `USER` | `USER`, `ADMIN` |
| `is_active` | Boolean | NOT NULL, default `True` | Soft-disable |
| `is_verified` | Boolean | NOT NULL, default `False` | Email verification |
| `created_at` | DateTime(tz) | NOT NULL, server default now | |
| `updated_at` | DateTime(tz) | NOT NULL, onupdate now | |

**Indexes:** unique index on `email` (implicit from UNIQUE). Consider `ix_users_created_at` for admin listing.

### 3.2 `subscriptions`

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | Integer | PK | |
| `user_id` | Integer | NOT NULL, FK→`users.id` ON DELETE CASCADE | |
| `plan` | Enum(`PlanTier`) | NOT NULL | `FREE`, `PRO`, `ENTERPRISE` |
| `status` | Enum(`SubscriptionStatus`) | NOT NULL | `ACTIVE`, `TRIALING`, `PAST_DUE`, `CANCELED`, `EXPIRED` |
| `external_customer_id` | String(120) | NULL | e.g. Stripe customer id |
| `external_subscription_id` | String(120) | NULL, UNIQUE | Provider sub id |
| `current_period_start` | DateTime(tz) | NULL | |
| `current_period_end` | DateTime(tz) | NULL | Used for entitlement checks |
| `cancel_at_period_end` | Boolean | NOT NULL, default `False` | |
| `created_at` / `updated_at` | DateTime(tz) | | |

**Indexes:** `ix_subscriptions_user_id`, partial/filtered lookups on `status`. One active subscription per user is enforced in the service layer (or a partial unique index on PostgreSQL: `WHERE status='ACTIVE'`).

### 3.3 `strategies`

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | Integer | PK | |
| `user_id` | Integer | NOT NULL, FK→`users.id` ON DELETE CASCADE | Owner |
| `name` | String(120) | NOT NULL | |
| `description` | Text | NULL | |
| `rules` | JSON | NOT NULL | Entry/exit logic + indicator refs (see §8.1) |
| `status` | Enum(`StrategyStatus`) | NOT NULL, default `DRAFT` | `DRAFT`, `ACTIVE`, `ARCHIVED` |
| `version` | Integer | NOT NULL, default 1 | Bumped on rule edits |
| `is_public` | Boolean | NOT NULL, default `False` | For future marketplace |
| `created_at` / `updated_at` | DateTime(tz) | | |

**Constraints/Indexes:** `UNIQUE(user_id, name)` so a user can't have two strategies with the same name; `ix_strategies_user_id`.

### 3.4 `indicators` (reference catalog)

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | Integer | PK | |
| `slug` | String(40) | NOT NULL, **UNIQUE** | `sma`, `ema`, `rsi`, `macd`, `bbands`, `atr`, `vwap`, `stoch_rsi` |
| `name` | String(80) | NOT NULL | Human label |
| `category` | Enum(`IndicatorCategory`) | NOT NULL | `TREND`, `MOMENTUM`, `VOLATILITY`, `VOLUME` |
| `default_params` | JSON | NOT NULL | e.g. `{"period":14}` for RSI |
| `description` | Text | NULL | |

Seeded via an Alembic data migration. Read-mostly; effectively static.

### 3.5 `assets`

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | Integer | PK | |
| `symbol` | String(30) | NOT NULL | Unified ccxt symbol, e.g. `BTC/USDT` |
| `base_asset` | String(20) | NOT NULL | `BTC` |
| `quote_asset` | String(20) | NOT NULL | `USDT` |
| `exchange` | Enum(`Exchange`) | NOT NULL | `BINANCE`, `BYBIT`, `OKX` |
| `is_active` | Boolean | NOT NULL, default `True` | Toggles ingestion |
| `created_at` | DateTime(tz) | | |

**Constraints/Indexes:** `UNIQUE(exchange, symbol)` — the same pair on two exchanges is two distinct assets (prices differ). `ix_assets_symbol`.

### 3.6 `historical_prices` — see full treatment in [§5](#5-historical_prices--time-series-ohlcv-at-scale)

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `asset_id` | Integer | **PK part 1**, FK→`assets.id` ON DELETE CASCADE | |
| `timeframe` | Enum(`Timeframe`) | **PK part 2** | `M1,M5,M15,H1,H4,D1` |
| `open_time` | DateTime(tz) | **PK part 3** | Candle open (UTC). Bar's canonical timestamp |
| `open` | Numeric(24,8) | NOT NULL | |
| `high` | Numeric(24,8) | NOT NULL | |
| `low` | Numeric(24,8) | NOT NULL | |
| `close` | Numeric(24,8) | NOT NULL | |
| `volume` | Numeric(30,8) | NOT NULL | Base-asset volume |
| `close_time` | DateTime(tz) | NULL | Candle close (derivable) |
| `quote_volume` | Numeric(30,8) | NULL | Quote-asset volume |
| `trades_count` | Integer | NULL | # trades in candle (exchange-provided) |

**Primary key:** composite `(asset_id, timeframe, open_time)` — this *is* the natural key and enforces candle uniqueness (also enabling idempotent upserts). See §5 for why this ordering, indexing, and PostgreSQL partitioning.

### 3.7 `backtests`

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | Integer / BigInteger | PK | |
| `user_id` | Integer | NOT NULL, FK→`users.id` ON DELETE CASCADE | |
| `strategy_id` | Integer | NOT NULL, FK→`strategies.id` ON DELETE RESTRICT | Can't delete a strategy with runs |
| `asset_id` | Integer | NOT NULL, FK→`assets.id` ON DELETE RESTRICT | |
| `timeframe` | Enum(`Timeframe`) | NOT NULL | Candle resolution used |
| `start_date` | DateTime(tz) | NOT NULL | Backtest window start |
| `end_date` | DateTime(tz) | NOT NULL | Backtest window end |
| `initial_capital` | Numeric(20,8) | NOT NULL, default 10000 | |
| `config` | JSON | NOT NULL | Fees, slippage, position sizing, snapshot of strategy rules (see §8.2) |
| `status` | Enum(`BacktestStatus`) | NOT NULL, default `PENDING` | `PENDING,RUNNING,COMPLETED,FAILED,CANCELED` |
| `error_message` | Text | NULL | Populated on `FAILED` |
| `started_at` | DateTime(tz) | NULL | |
| `finished_at` | DateTime(tz) | NULL | |
| `created_at` | DateTime(tz) | NOT NULL | |

**Constraints/Indexes:** `CHECK(end_date > start_date)`, `CHECK(initial_capital > 0)`; `ix_backtests_user_created (user_id, created_at DESC)` for "list my backtests"; `ix_backtests_strategy_id`.

### 3.8 `trades`

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | BigInteger | PK | High row count |
| `backtest_id` | Integer/BigInteger | NOT NULL, FK→`backtests.id` ON DELETE CASCADE | |
| `side` | Enum(`TradeSide`) | NOT NULL | `LONG`, `SHORT` |
| `entry_time` | DateTime(tz) | NOT NULL | |
| `entry_price` | Numeric(24,8) | NOT NULL | |
| `exit_time` | DateTime(tz) | NULL | Null while open (final bar) |
| `exit_price` | Numeric(24,8) | NULL | |
| `quantity` | Numeric(30,8) | NOT NULL | Position size (base units) |
| `fees` | Numeric(20,8) | NOT NULL, default 0 | Total round-trip fees |
| `slippage` | Numeric(20,8) | NOT NULL, default 0 | Modeled slippage cost |
| `pnl` | Numeric(24,8) | NULL | Net P&L in quote currency |
| `pnl_pct` | Numeric(12,6) | NULL | Return on the trade |
| `exit_reason` | String(40) | NULL | `signal`, `stop_loss`, `take_profit`, `end_of_data` |
| `bar_index` | Integer | NULL | Entry bar ordinal for chart markers |

**Indexes:** `ix_trades_backtest_id (backtest_id)` and often `ix_trades_backtest_entry (backtest_id, entry_time)` for ordered trade-history pagination.

### 3.9 `reports`

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | Integer | PK | |
| `backtest_id` | Integer/BigInteger | NOT NULL, FK→`backtests.id` ON DELETE CASCADE, **UNIQUE** | 1:1 with backtest |
| `metrics` | JSON | NOT NULL | Full metric bundle (superset, see §8.4) |
| `total_return` | Numeric(20,8) | NULL | Promoted for sorting/filtering |
| `net_profit` | Numeric(24,8) | NULL | |
| `sharpe_ratio` | Numeric(12,6) | NULL | Promoted (leaderboards) |
| `max_drawdown` | Numeric(12,6) | NULL | Promoted |
| `win_rate` | Numeric(6,4) | NULL | |
| `profit_factor` | Numeric(12,6) | NULL | |
| `num_trades` | Integer | NULL | |
| `equity_curve` | JSON | NULL | Sampled series for charting (or offloaded, §8.4) |
| `export_pdf_path` | String(512) | NULL | Object-storage key/path |
| `export_csv_path` | String(512) | NULL | |
| `export_json_path` | String(512) | NULL | |
| `created_at` | DateTime(tz) | NOT NULL | |

Columns like `sharpe_ratio`, `total_return`, `max_drawdown` are **promoted out of the JSON** because they are the sort/filter keys on the reports/leaderboard screens; the JSON `metrics` remains the complete authoritative record.

---

## 4. SQLAlchemy 2.0 Modeling Conventions

### 4.1 Base class & naming convention

Use the modern `DeclarativeBase` (2.0 style) with an explicit **naming convention** on the `MetaData` — this is essential for Alembic to generate stable, portable constraint names across SQLite and PostgreSQL (SQLite otherwise auto-names constraints unpredictably, which breaks batch migrations).

```python
# app/database/base.py
from datetime import datetime
from sqlalchemy import MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
```

### 4.2 Timestamps mixin

```python
# app/database/mixins.py
class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
```

Use `server_default=func.now()` (DB-side) rather than a Python default so timestamps are correct even for bulk inserts and raw SQL. `func.now()` renders to `CURRENT_TIMESTAMP` on both SQLite and PostgreSQL.

### 4.3 `Mapped[]` / `mapped_column` style + relationships

```python
# app/models/backtest.py
from typing import Optional
from sqlalchemy import ForeignKey, Numeric, Enum as SAEnum, Index, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

class Backtest(Base, TimestampMixin):
    __tablename__ = "backtests"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    strategy_id: Mapped[int] = mapped_column(
        ForeignKey("strategies.id", ondelete="RESTRICT")
    )
    asset_id: Mapped[int] = mapped_column(
        ForeignKey("assets.id", ondelete="RESTRICT")
    )
    timeframe: Mapped["Timeframe"] = mapped_column(SAEnum(Timeframe, name="timeframe"))
    start_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    end_date: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    initial_capital: Mapped[Decimal] = mapped_column(Numeric(20, 8), default=Decimal("10000"))
    config: Mapped[dict] = mapped_column(JSONB_or_JSON)          # see §4.4
    status: Mapped["BacktestStatus"] = mapped_column(
        SAEnum(BacktestStatus, name="backtest_status"), default=BacktestStatus.PENDING
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # relationships
    user: Mapped["User"] = relationship(back_populates="backtests")
    strategy: Mapped["Strategy"] = relationship(back_populates="backtests")
    trades: Mapped[list["Trade"]] = relationship(
        back_populates="backtest",
        cascade="all, delete-orphan",
        passive_deletes=True,       # let the DB FK ON DELETE CASCADE do the work
    )
    report: Mapped[Optional["Report"]] = relationship(
        back_populates="backtest", cascade="all, delete-orphan",
        passive_deletes=True, uselist=False,
    )

    __table_args__ = (
        CheckConstraint("end_date > start_date", name="end_after_start"),
        CheckConstraint("initial_capital > 0", name="positive_capital"),
        Index("ix_backtests_user_created", "user_id", "created_at"),
    )
```

Key conventions:
- **`Mapped[int]` (non-Optional) ⇒ `NOT NULL`; `Mapped[Optional[str]]` ⇒ nullable.** Nullability is inferred from the type annotation — do not also pass `nullable=` redundantly except when overriding.
- Use `back_populates` on *both* sides (explicit) rather than `backref`.
- Use `passive_deletes=True` together with DB-level `ON DELETE CASCADE` so deletes happen in one SQL statement instead of the ORM loading and deleting children row-by-row.
- For collections that are large (e.g. `trades`), leave the default lazy loading but always load explicitly with `selectinload()` in queries; never rely on implicit lazy loads in async code (they raise).

### 4.4 Enums, JSON, Numeric, and dialect-aware types

**Enums.** Define Python `enum.Enum` and map with `SAEnum(..., name=...)`. On PostgreSQL this creates a native `ENUM` type; on SQLite it becomes a `VARCHAR` + `CHECK`. Always pass an explicit `name=` (Postgres requires a type name) and set `native_enum=True` is the default. Store the *value* strings, and treat enum sets as append-only (removing a value is a breaking migration on Postgres).

```python
import enum
class Timeframe(str, enum.Enum):
    M1 = "1m"; M5 = "5m"; M15 = "15m"; H1 = "1h"; H4 = "4h"; D1 = "1d"

class TradeSide(str, enum.Enum):
    LONG = "long"; SHORT = "short"

class BacktestStatus(str, enum.Enum):
    PENDING="pending"; RUNNING="running"; COMPLETED="completed"
    FAILED="failed"; CANCELED="canceled"
```

**JSON — the portable pattern.** Use SQLAlchemy's `JSON` type with a PostgreSQL `JSONB` variant so prod gets indexable binary JSON while dev SQLite uses its native JSON1:

```python
from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

# JSONB on PostgreSQL, JSON elsewhere (SQLite):
JSONVariant = JSON().with_variant(JSONB(), "postgresql")
```

Use `JSONVariant` for `strategies.rules`, `backtests.config`, `reports.metrics`, `reports.equity_curve`, `indicators.default_params`. `JSONB` supports GIN indexing and containment operators in prod; SQLite stores it as `TEXT` with JSON1 functions available.

**Numeric/money.** Always `Numeric(precision, scale)` for prices, volumes, capital, and P&L — never `Float`. Caveat: **SQLite has no real DECIMAL type** — it stores `NUMERIC` affinity and SQLAlchemy returns `Decimal` by processing the value; arithmetic done *inside* SQLite is float-based. This is fine for dev because all financial arithmetic is done in Python (the backtesting engine), not in SQL. On PostgreSQL `NUMERIC` is exact.

**Timezone-aware datetimes.** Use `DateTime(timezone=True)` everywhere. On PostgreSQL this is `TIMESTAMPTZ` (stored as UTC, correct). On SQLite the `timezone=True` flag is essentially ignored (SQLite has no tz type) — so **enforce a rule: all datetimes written are tz-aware UTC** (`datetime.now(timezone.utc)`), and never write naive datetimes. This keeps dev/prod behavior identical.

**Reusable Annotated types (2.0 idiom).** Bundle common column configs with PEP 593 `Annotated` for DRY definitions:

```python
from typing import Annotated
from decimal import Decimal
price = Annotated[Decimal, mapped_column(Numeric(24, 8))]
volume = Annotated[Decimal, mapped_column(Numeric(30, 8))]
# usage: open: Mapped[price]
```

### 4.5 Engine & session setup (async, both dialects)

```python
# app/database/session.py
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

# dev:  sqlite+aiosqlite:///./dev.db
# prod: postgresql+asyncpg://user:pass@host:5432/backtester
engine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.SQL_ECHO,
    pool_pre_ping=True,
    # pool args apply to Postgres; SQLite ignores/uses NullPool-ish behavior
    pool_size=settings.DB_POOL_SIZE if not is_sqlite else None,
    max_overflow=settings.DB_MAX_OVERFLOW if not is_sqlite else None,
    pool_recycle=1800,
    connect_args={"check_same_thread": False} if is_sqlite else {},
)

SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async def get_session() -> AsyncIterator[AsyncSession]:   # FastAPI dependency
    async with SessionLocal() as session:
        yield session
```

`expire_on_commit=False` is **required** for async (per SQLAlchemy asyncio docs) so attributes remain accessible after commit without triggering a lazy reload. Enable SQLite `PRAGMA foreign_keys=ON` and `journal_mode=WAL` via an engine `connect` event for dev correctness/concurrency.

---

## 5. `historical_prices` — Time-Series OHLCV at Scale

### 5.1 Why it is the largest table

Row count grows as `assets × timeframes × candles_per_timeframe_over_history`. Rough per-asset-year counts:

| Timeframe | Candles / year / asset |
|-----------|------------------------|
| 1m | ~525,600 |
| 5m | ~105,120 |
| 15m | ~35,040 |
| 1h | ~8,760 |
| 4h | ~2,190 |
| 1d | ~365 |
| **Sum (all 6)** | **~677,000 rows / asset / year** |

With 50 assets and 5 years of history that is **~170 million rows** — dominated by the 1m series. Every other table (users, strategies, backtests, trades) is in the thousands-to-millions range at most. This table alone dictates the storage and indexing strategy.

### 5.2 Composite primary key (natural key)

```
PRIMARY KEY (asset_id, timeframe, open_time)
```

Rationale:
- **Uniqueness of a candle is intrinsic**: one (asset, timeframe, open_time) = exactly one candle. Making that the PK enforces dedup at the storage layer and makes ingestion idempotent (upsert on conflict — §7.4).
- **Column order matters.** `(asset_id, timeframe, open_time)` is the exact prefix used by the hot query "load candles for one asset + timeframe over a date range." The PK's underlying index (clustered on SQLite/most engines) directly serves range scans on `open_time` within a fixed `(asset_id, timeframe)`.
- No surrogate `id` is needed. (If a downstream tool insists on a single-column PK, add a `BigInteger id` PK and a `UNIQUE(asset_id, timeframe, open_time)` constraint — but the composite PK is preferred and saves an index + 8 bytes/row.)

There is no separate secondary index needed for the primary read path because the PK covers it. Optionally add `ix_hp_opentime (open_time)` only if you run cross-asset time-slice queries.

### 5.3 PostgreSQL partitioning & retention

At >100M rows, use **declarative range partitioning** on `open_time` (monthly or quarterly partitions), optionally sub-listed by `timeframe`:

- Query planner prunes partitions to only the months intersecting the backtest window → far less I/O.
- Retention = `DETACH`/`DROP` an old partition instead of a giant `DELETE` (instant, no vacuum bloat).
- Per-partition indexes stay small and cache-friendly.

Note: a partitioned table's PK/unique key **must include the partition key**, so the composite `(asset_id, timeframe, open_time)` with `open_time` as partition column satisfies this naturally.

### 5.4 Should prod use TimescaleDB?

**Recommended for production at scale — as an optional, drop-in enhancement**, because it is a PostgreSQL extension and keeps the same SQLAlchemy models:

- **Hypertables** auto-create/route time chunks (no manual partition management PostgreSQL otherwise requires) and give 10–100× speedups on time-bounded queries via chunk exclusion.
- **Native columnar compression** reduces historical OHLCV storage by up to ~90% — very impactful for the 1m series.
- **Continuous aggregates** can auto-roll 1m candles up to 5m/15m/1h/4h/1d, so you can store only the base resolution and materialize the rest. This is a strong architectural option: **store 1m only, derive higher timeframes**, cutting base row growth dramatically.

Decision guidance:
- **Dev / early prod:** plain PostgreSQL (or SQLite in dev). No extension dependency.
- **Prod at scale (tens of assets × years × 1m):** enable TimescaleDB. The migration is additive — `SELECT create_hypertable('historical_prices', 'open_time')` in an Alembic migration guarded to run only on PostgreSQL with the extension present.
- Keep the ORM model identical either way; Timescale is transparent to SQLAlchemy queries.

### 5.5 Storage sizing (rough)

Per row: ~5–7 `NUMERIC(24,8)` values + 2–3 timestamps + small ints ≈ **60–100 bytes** logical, ~**100–150 bytes** on PostgreSQL with row overhead and the PK index. So:

- 1 asset × 5y × all 6 timeframes ≈ 3.4M rows ≈ **~0.4–0.6 GB** (heap + index).
- 50 assets × 5y ≈ 170M rows ≈ **~20–30 GB** uncompressed.
- With TimescaleDB compression (~10×) → **~2–3 GB**. Storing 1m-only + continuous aggregates cuts raw further.

Plan prod on PostgreSQL with partitioning + Timescale compression; budget tens of GB before compression.

---

## 6. SQLite → PostgreSQL Migration Path (Alembic)

### 6.1 Keeping migrations portable

- **Single migration history** runs against both dialects. Configure Alembic `env.py` with `render_as_batch=True` so SQLite ALTERs use the "move-and-copy" batch strategy (create temp table → `INSERT ... SELECT` → drop → rename); the same code emits plain `ALTER` on PostgreSQL.
- **Set the naming convention** (§4.1) on `MetaData` and pass it to `target_metadata` in `env.py`. Without stable constraint names, SQLite batch mode can't reliably drop/recreate constraints.
- Use `compare_type=True` and `compare_server_default=True` in `context.configure(...)` for accurate autogenerate.
- **Autogenerate is a starting point, not gospel** — always review generated scripts, especially for enum changes, JSON columns, and indexes.

### 6.2 Dialect differences to watch

| Concern | SQLite (dev) | PostgreSQL (prod) | Portable approach |
|---------|--------------|-------------------|-------------------|
| **Autoincrement PK** | `INTEGER PRIMARY KEY` rowid | `SERIAL`/`IDENTITY` | Use `Mapped[int] = mapped_column(primary_key=True)`; SQLAlchemy picks correct DDL per dialect. Use `BigInteger` for `trades.id`. |
| **Enums** | `VARCHAR` + `CHECK` | native `ENUM` type | `SAEnum(..., name=...)`. Adding a value on PG needs `ALTER TYPE ... ADD VALUE` (write a manual op); on SQLite just a CHECK rewrite. Never reorder/remove values. |
| **JSON** | JSON1 over `TEXT` | `JSON`/`JSONB` | `JSON().with_variant(JSONB(), "postgresql")`. **Do not** `CAST(x AS JSON)` in a SQLite batch migration (known Alembic bug: SQLite turns `CAST(... AS JSON)` into literal `0`, causing data loss) — copy the column without a cast. |
| **Timezone datetime** | no tz type (stored as text) | `TIMESTAMPTZ` | `DateTime(timezone=True)` + enforce tz-aware UTC in app code so behavior matches. |
| **`NUMERIC`/DECIMAL** | affinity only; float math internally | exact `NUMERIC` | Do all money math in Python; store as `Numeric`. |
| **`ALTER COLUMN` / drop-column / add-constraint** | limited; needs batch mode | full support | `render_as_batch=True`. |
| **Foreign keys in batch mode** | table is recreated — FKs *to* it can break | fine | Order migrations carefully; may need to defer/recreate dependent FKs. |
| **Boolean** | `INTEGER 0/1` | native `BOOLEAN` | `Boolean` type — handled automatically. |
| **Partitioning / hypertables** | n/a | declarative partitions / TimescaleDB | Guard PG-only ops in migrations with `if op.get_bind().dialect.name == "postgresql":`. |

### 6.3 Recommended workflow

1. Develop and autogenerate migrations against SQLite; review each script.
2. Run a **CI job that applies the full migration chain against a real PostgreSQL** (Docker) and runs a subset of "functional" tests — this catches dialect drift early (the standard "develop on SQLite, deploy on PostgreSQL" pattern).
3. For data-heavy one-way moves (actual dev-DB → prod data transfer), don't rely on Alembic — use `pgloader` or an export/import script; Alembic manages *schema*, not bulk data.
4. Keep PG-specific objects (partitions, `create_hypertable`, GIN indexes on `JSONB`) in dialect-guarded migration branches so SQLite dev still runs the same head revision.

---

## 7. Market Data Ingestion with ccxt

### 7.1 Why ccxt

`ccxt` provides a **unified `fetch_ohlcv(symbol, timeframe, since, limit)`** across Binance, Bybit, OKX (and 100+ others), returning candles as `[timestamp_ms, open, high, low, close, volume]`. This normalizes the three required exchanges behind one interface, so `assets.exchange` simply selects which ccxt client to instantiate. Use the **async variant** (`ccxt.async_support`) to match the FastAPI/asyncpg stack.

Map platform `Timeframe` enum → ccxt timeframe strings (they already match: `1m,5m,15m,1h,4h,1d`).

### 7.2 Two ingestion jobs

**A. Backfill (historical).** For each active asset × timeframe, page backward/forward across the full desired history:

- Start at the earliest desired `since` (ms epoch). Call `fetch_ohlcv(symbol, tf, since=cursor, limit=EXCHANGE_MAX)`.
- Advance `cursor = last_candle_open_time + timeframe_ms` and repeat until you reach "now" or an empty/short page.
- Respect each exchange's **max `limit`** (Binance ~1000, Bybit ~1000/200 depending, OKX ~100–300). Requesting more than the max silently returns only the max (or, on some venues, 1 candle) — so cap `limit` to the known per-exchange maximum and page.
- Prefer ccxt's built-in pagination when available: pass `params={"paginate": True}` and tune `paginationCalls` / `maxEntriesPerRequest`; for OHLCV ccxt can do **deterministic pagination** (pre-computed boundaries → concurrent requests) for speed.

**B. Incremental update (cron / scheduler).** Runs every timeframe interval (or a single 1m job if deriving higher TFs):

- Read `MAX(open_time)` from `historical_prices` for the (asset, timeframe).
- `fetch_ohlcv(since=last_open_time)` (re-fetch the last stored candle so a candle that was still forming last run gets its final values), then **upsert**.
- Ignore the still-open current candle (its `close_time` is in the future) unless you intentionally store live-forming candles.

### 7.3 Rate-limit handling

- Instantiate clients with `enableRateLimit=True` — ccxt then throttles to each exchange's documented rate limit automatically.
- Wrap calls with retry + exponential backoff on `ccxt.RateLimitExceeded`, `ccxt.DDoSProtection`, `ccxt.NetworkError`, `ccxt.ExchangeNotAvailable` (retryable) vs `ccxt.BadSymbol`, `ccxt.AuthenticationError` (fail fast).
- Serialize per-exchange (one client per exchange, bounded concurrency) so parallel asset backfills don't collectively blow the shared IP rate limit.
- Persist a per-(asset,timeframe) **ingestion cursor / checkpoint** so a crashed backfill resumes instead of restarting.

### 7.4 Dedup / upsert strategy

The composite PK `(asset_id, timeframe, open_time)` makes writes idempotent. Use dialect-native upsert:

- **PostgreSQL:** `insert(...).on_conflict_do_update(index_elements=[asset_id, timeframe, open_time], set_={...})` (from `sqlalchemy.dialects.postgresql`).
- **SQLite:** `insert(...).on_conflict_do_update(...)` (from `sqlalchemy.dialects.sqlite`) — same shape.
- Batch inserts in chunks (e.g. 500–1000 rows) inside a transaction; on re-fetch of the last forming candle, the upsert overwrites OHLCV with the finalized values.

Keep a thin dialect switch that picks the right `insert` builder; the row payload is identical.

### 7.5 Data validation

Before/while persisting, validate:
- **Schema/typing:** 6-tuple with numeric OHLCV, monotonic non-null timestamp.
- **Sanity:** `low ≤ open,close ≤ high`, `low ≤ high`, `volume ≥ 0`, prices > 0.
- **Ordering:** candles strictly increasing in `open_time`; drop/repair duplicates and out-of-order rows (exchanges occasionally return overlaps at page boundaries — the upsert PK absorbs these).
- **Gap detection:** after ingest, verify `open_time` deltas equal the timeframe interval; record gaps (missing candles from exchange downtime/delistings) in an ingestion log so the backtesting engine can be told a series has holes. Optionally forward-fill or mark, but **never silently fabricate** OHLCV.
- Record per-run stats (rows fetched, upserted, gaps found) — surfaces silent ingestion failures.

### 7.6 How candles feed the backtesting engine

1. Backtest request specifies `asset_id`, `timeframe`, `start_date`, `end_date`.
2. Engine loads candles with the hot-path query (§9) — a single indexed range scan on the composite PK, streamed in `open_time` order into a DataFrame / typed array.
3. Indicators (SMA/EMA/RSI/MACD/Bollinger/ATR/VWAP/StochRSI) are computed in-memory over that array (pandas/numpy/pandas-ta), never in SQL.
4. Engine iterates bars, applies entry/exit rules, models fees + slippage, emits `Trade` rows and an equity series.
5. Results persisted: `trades` (bulk insert), `reports` (metrics + equity curve), `backtests.status → COMPLETED`.

For large windows, load candles in a streaming/`yield_per` fashion to bound memory; validate at load time that the requested range is covered by ingested data (fail with a clear "data not available for range" error otherwise).

---

## 8. Strategy, Backtest, Trade & Report Storage

### 8.1 `strategies.rules` — JSON

Strategy logic is variable-shape and user-authored, so a JSON document beats a rigid schema:

```json
{
  "indicators": [
    {"ref": "ema", "params": {"period": 50}, "alias": "ema_fast"},
    {"ref": "ema", "params": {"period": 200}, "alias": "ema_slow"},
    {"ref": "rsi", "params": {"period": 14}, "alias": "rsi"}
  ],
  "entry": {"all": [
    {"crosses_above": ["ema_fast", "ema_slow"]},
    {"lt": ["rsi", 70]}
  ]},
  "exit": {"any": [
    {"crosses_below": ["ema_fast", "ema_slow"]},
    {"stop_loss_pct": 5},
    {"take_profit_pct": 10}
  ]}
}
```

- `ref` values map to `indicators.slug` (validated against the catalog on save).
- Validate the whole document with a **Pydantic** model at the API boundary before persisting — JSON-in-DB does not mean unvalidated.
- Normalized alternative (`strategy_indicators` junction) is only warranted if you need SQL-level analytics like "how many strategies use RSI"; deferred (YAGNI).

### 8.2 `backtests.config` — JSON + snapshot

`config` stores run parameters **and a frozen copy of the strategy rules** at execution time:

```json
{
  "fees": {"maker": 0.001, "taker": 0.001},
  "slippage": {"model": "fixed_bps", "value": 5},
  "position_sizing": {"type": "percent_equity", "value": 100},
  "leverage": 1,
  "strategy_snapshot": { "...copy of strategies.rules at run time..." }
}
```

Snapshotting makes a backtest **reproducible even after the strategy is later edited** — critical for a research tool. This is why `strategy_id` uses `ON DELETE RESTRICT` while the run stays self-contained.

### 8.3 `trades` — normalized rows

Trades are strictly normalized (not JSON) because they are queried, aggregated, paginated, and charted individually, and there can be many per backtest. Each row is one round-trip position with entry/exit, costs, and computed P&L (see §3.8). `bar_index` supports plotting buy/sell markers on the candlestick chart without re-deriving positions.

### 8.4 `reports` — computed metrics + artifacts

- **JSON `metrics`** = the authoritative full bundle (Total Return, Net Profit, Win/Loss Rate, Sharpe, Sortino, Profit Factor, Max Drawdown, Avg Trade, # Trades, exposure, CAGR, etc.).
- **Promoted scalar columns** (`sharpe_ratio`, `total_return`, `max_drawdown`, `win_rate`, `profit_factor`, `num_trades`) duplicate the sort/filter keys for indexed leaderboard/report-list queries.
- **`equity_curve`** JSON holds a downsampled series for charting. If curves get large (long 1m backtests), store the full series as a JSON/Parquet artifact in object storage and keep only a sampled preview in the DB.
- **Export artifacts** (PDF/CSV/JSON) are generated files; store **paths/keys** to object storage (S3/GCS/local volume) in `export_*_path`, not the blobs themselves.

Reports are written once at backtest completion (1:1, enforced by `UNIQUE(backtest_id)`).

---

## 9. Indexing & Hot-Path Query Patterns

| # | Hot path | Query shape | Index used |
|---|----------|-------------|------------|
| 1 | **Load candles** for backtest engine | `WHERE asset_id=? AND timeframe=? AND open_time BETWEEN ? AND ? ORDER BY open_time` | Composite **PK** `(asset_id, timeframe, open_time)` — pure range scan, no sort needed |
| 2 | **Incremental cursor** | `SELECT max(open_time) WHERE asset_id=? AND timeframe=?` | Same PK prefix (index-only max) |
| 3 | **List a user's backtests** | `WHERE user_id=? ORDER BY created_at DESC LIMIT/OFFSET` | `ix_backtests_user_created (user_id, created_at DESC)` |
| 4 | **Fetch trades for a backtest** | `WHERE backtest_id=? ORDER BY entry_time` | `ix_trades_backtest_entry (backtest_id, entry_time)` |
| 5 | **Report list / leaderboard** | `WHERE ... ORDER BY sharpe_ratio DESC` | index on promoted `reports.sharpe_ratio` (+ `total_return`) |
| 6 | **User's strategies** | `WHERE user_id=? ` | `ix_strategies_user_id`; `UNIQUE(user_id, name)` |
| 7 | **Asset lookup for ingestion** | `WHERE exchange=? AND symbol=?` | `UNIQUE(exchange, symbol)` |

Guidelines:
- Always paginate list endpoints (keyset pagination on `(created_at, id)` preferred over `OFFSET` for deep lists).
- Use `selectinload()` for `backtest.trades` / `backtest.report` to avoid N+1 and async lazy-load errors.
- On PostgreSQL, add a **GIN index** on `JSONB` columns only if you actually query inside them (e.g. searching strategies by indicator); otherwise skip — JSON columns are mostly whole-document read/write here.
- Let the composite PK do double duty for `historical_prices`; avoid redundant single-column indexes that bloat the largest table.

---

## 10. Storage Sizing & Retention

- **Dominant table:** `historical_prices` (see §5.5). Everything else is negligible by comparison.
- **Retention policy:** keep full history for `1h/4h/1d` (cheap, useful for long backtests); consider capping `1m` retention (e.g. 1–2 years) or offloading cold 1m partitions to compressed storage. On TimescaleDB use compression + retention policies; on plain PostgreSQL use partition `DROP`.
- **Derive-don't-store option:** storing only 1m and deriving 5m/15m/1h/4h/1d via TimescaleDB continuous aggregates (or on-the-fly resampling in the engine) trades a little query cost for a large storage reduction — recommended once the 1m table dominates.
- **Backups:** the relational core (users/subscriptions/strategies/backtests/trades/reports) is small and business-critical → frequent logical backups. `historical_prices` is large but **reconstructible from exchanges** → back up less aggressively (or re-ingest on disaster).

---

## 11. References

- SQLAlchemy 2.0 — [Declarative table config](https://docs.sqlalchemy.org/en/20/orm/declarative_tables.html), [Mixins](https://docs.sqlalchemy.org/en/20/orm/declarative_mixins.html), [asyncio](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html)
- Alembic — [Batch migrations for SQLite](https://alembic.sqlalchemy.org/en/latest/batch.html), [Tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
- Alembic known issue — [SQLite `CAST(x AS JSON)` data loss in batch mode (#697)](https://github.com/sqlalchemy/alembic/issues/697)
- DateTime across time zones — [Postgres + SQLAlchemy + Alembic (V. Zhang)](https://vivianyzhang.com/lessons-learned-handling-datetime-across-time-zones-in-postgres-with-sqlalchemy-and-alembic/)
- ccxt — [Manual (fetch_ohlcv, pagination, rate limiting)](https://github.com/ccxt/ccxt/wiki/manual), [Fetching >1000 candles (M. Levi)](https://manuellevi.com/how-to-get-more-data-price-data-using-ccxt/)
- TimescaleDB — [OHLC candles pipeline tutorial](https://tradermade.com/tutorials/6-steps-fx-stock-ticks-ohlc-timescaledb), [Hypertable best practices (TigerData)](https://www.tigerdata.com/learn/best-practices-time-series-data-modeling-single-or-multiple-partitioned-tables-aka-hypertables), [Designing hypertables](https://oneuptime.com/blog/post/2026-01-26-timescaledb-hypertables/view)
- FastAPI + async SQLAlchemy 2.0 — [Example repo](https://github.com/seapagan/fastapi_async_sqlalchemy2_example), [Setup guide (B. Karaal)](https://berkkaraal.com/blog/2024/09/19/setup-fastapi-project-with-async-sqlalchemy-2-alembic-postgresql-and-docker/)

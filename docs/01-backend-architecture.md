# Backend Architecture Reference — Crypto Backtesting Platform

> **Scope:** FastAPI + SQLAlchemy 2.0 + Alembic + SQLite (dev) → PostgreSQL (prod), JWT auth, Docker + Uvicorn + Nginx. Frontend on Vercel (Next.js), backend on Docker.
> **Audience:** Backend engineers building the `app/` package.
> **Status:** Opinionated reference. Decisions are marked **DECISION** with rationale. Confirmed against current (2025/2026) FastAPI guidance.

---

## 0. TL;DR — Key Decisions

| # | Decision | Rationale |
|---|----------|-----------|
| 1 | **Layered clean architecture** (`api → schemas → services → models`, with `core`/`database`/`utils` as cross-cutting) | Keeps business logic out of routes; enables testing services without HTTP; enforces a one-way dependency rule. |
| 2 | **Async I/O for the web layer, threadpool/worker for backtests** | HTTP + DB are I/O-bound (async wins). The backtesting engine is **CPU-bound** and must never run on the request event loop. |
| 3 | **Backtests execute in a dedicated worker queue (Celery for prod, threadpool for MVP)** | A CPU-bound backtest blocks the event loop and starves every other request. Offload it. |
| 4 | **`pydantic-settings` `BaseSettings` for all config**, `.env` in dev, real env vars/secrets manager in prod | Type-validated config, no secrets in code, fail-fast at startup. |
| 5 | **App factory + `lifespan` context manager** (not deprecated `@app.on_event`) | Clean startup/shutdown of pooled resources; testable app construction. |
| 6 | **Consistent response envelope + centralized exception handlers** | Predictable API contract for the Next.js client; no leaked stack traces. |
| 7 | **Alembic owns the schema in every environment** (no `create_all` in prod) | Reproducible, reviewable migrations; SQLite→Postgres parity. |
| 8 | **`slowapi` rate limiting, CORS, security-header middleware, Nginx TLS termination** | Defense in depth mandated by the spec's security section. |
| 9 | **pytest + httpx `AsyncClient` (ASGITransport), 80%+ coverage** | Fast in-process tests, no live server, deterministic. |

---

## 1. Clean Architecture Layering

### 1.1 The layers

```
┌─────────────────────────────────────────────────────────────┐
│  api/        Routers. HTTP concerns ONLY: parse request,     │
│              call a service, shape the response.             │
├─────────────────────────────────────────────────────────────┤
│  schemas/    Pydantic v2 models. The wire contract           │
│              (validation + serialization) at the boundary.   │
├─────────────────────────────────────────────────────────────┤
│  services/   Business logic. Orchestration, transactions,    │
│              domain rules. Knows NOTHING about HTTP.         │
├─────────────────────────────────────────────────────────────┤
│  models/     SQLAlchemy ORM entities. Persistence shape.     │
└─────────────────────────────────────────────────────────────┘

Cross-cutting (used by any layer, depend on nothing above them):
  core/      config, security (JWT/hashing), logging, exceptions
  database/  engine, session factory, Base, get_db dependency
  utils/     pure helpers (datetime, pagination, math), no I/O side effects
```

### 1.2 The dependency rule

**Dependencies point inward and downward only.** A router may import a service; a service may import models, schemas, core, and utils. **Nothing lower may import a router.** Services never import from `api/`. Models never import services. This is the single rule that keeps the codebase from collapsing into a ball of mud.

```
api  ──►  services  ──►  models
 │            │            
 └──► schemas ┘   (both api and services speak schemas)
              │
   core / database / utils  (leaf dependencies — imported by all, import none of the above)
```

### 1.3 Why business logic must be separate from routes

This is the platform's most important structural decision, and the spec calls it out explicitly ("Separate business logic from API routes").

1. **Testability.** A `BacktestService.run(...)` can be unit-tested with a DB session and a fixture strategy — no ASGI, no HTTP client, no auth token. Route handlers, by contrast, require the full request stack. Business logic in routes is business logic you can only test through HTTP.
2. **Reuse.** The backtesting logic will be triggered from an HTTP route *today*, but from a Celery worker, a scheduled job, and (per the spec's "Future Features") paper/live trading *tomorrow*. If the logic lives in a service, all four call sites share it. If it lives in the route, it is trapped.
3. **Thin, reviewable routes.** A route should read like a table of contents: authenticate, validate, delegate, respond. When a route exceeds ~15 lines it is almost always doing a service's job.
4. **Transaction boundaries live in one place.** Services own `commit`/`rollback`. Routes translating exceptions into HTTP status codes stay dumb.

**Anti-pattern (logic in the route):**
```python
@router.post("/backtests")
async def create_backtest(payload: BacktestCreate, db: DbDep):
    candles = await db.execute(select(HistoricalPrice)...)   # data access in route
    result = run_engine(candles, payload.rules)              # CPU-bound work on event loop!
    db.add(Backtest(...)); await db.commit()                 # transaction in route
    return result
```

**Correct (thin route, delegating to a service):**
```python
@router.post("/backtests", response_model=BacktestResponse, status_code=202)
async def create_backtest(payload: BacktestCreate, db: DbDep, user: CurrentUserDep):
    return await BacktestService(db).enqueue(user_id=user.id, payload=payload)
```

---

## 2. Recommended Folder Tree

Matches the spec's `app/ api/ models/ schemas/ services/ core/ database/ utils/`. The spec's domains — auth, users, strategies, backtests, reports, assets, indicators — each get a file per layer.

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py                     # App factory, lifespan, middleware wiring
│   │
│   ├── api/                        # Routers — one module per domain
│   │   ├── __init__.py
│   │   ├── deps.py                 # Shared FastAPI dependencies (get_db, get_current_user, pagination)
│   │   ├── router.py               # Aggregates all domain routers under /api
│   │   ├── auth.py                 # /api/auth   (login, refresh, register, verify-email)
│   │   ├── users.py                # /api/users
│   │   ├── strategies.py           # /api/strategies
│   │   ├── backtests.py            # /api/backtests
│   │   ├── reports.py              # /api/reports  (PDF/CSV/JSON export)
│   │   ├── assets.py               # /api/assets
│   │   └── indicators.py           # /api/indicators
│   │
│   ├── schemas/                    # Pydantic v2 request/response models
│   │   ├── __init__.py
│   │   ├── common.py               # ResponseEnvelope, PageMeta, ErrorDetail
│   │   ├── auth.py                 # Token, TokenPair, LoginRequest
│   │   ├── user.py
│   │   ├── strategy.py
│   │   ├── backtest.py             # BacktestCreate, BacktestResponse, BacktestStatus
│   │   ├── report.py               # ReportStats (Sharpe, profit factor, drawdown, ...)
│   │   ├── asset.py
│   │   └── indicator.py            # IndicatorConfig (SMA/EMA/RSI/MACD/BB/ATR/VWAP/StochRSI)
│   │
│   ├── services/                   # Business logic — one class per domain
│   │   ├── __init__.py
│   │   ├── auth_service.py
│   │   ├── user_service.py
│   │   ├── strategy_service.py
│   │   ├── backtest_service.py     # Orchestrates load → indicators → rules → stats → persist
│   │   ├── report_service.py       # Stats computation + export rendering
│   │   ├── asset_service.py
│   │   ├── market_data_service.py  # OHLCV ingestion from Binance/Bybit/OKX
│   │   └── engine/                 # The backtesting engine (pure, CPU-bound, framework-free)
│   │       ├── __init__.py
│   │       ├── runner.py           # run(candles, strategy) -> BacktestResult  (sync, pure)
│   │       ├── indicators.py       # SMA, EMA, RSI, MACD, Bollinger, ATR, VWAP, StochRSI
│   │       ├── execution.py        # entry/exit rule evaluation, fees, slippage
│   │       └── metrics.py          # returns, win rate, Sharpe, profit factor, max drawdown
│   │
│   ├── models/                     # SQLAlchemy 2.0 ORM (Mapped[] style)
│   │   ├── __init__.py             # import all models so Alembic autogenerate sees them
│   │   ├── base.py                 # DeclarativeBase + TimestampMixin
│   │   ├── user.py
│   │   ├── subscription.py
│   │   ├── strategy.py
│   │   ├── indicator.py
│   │   ├── asset.py
│   │   ├── historical_price.py     # OHLCV candles (asset_id, timeframe, ts, o/h/l/c/v)
│   │   ├── backtest.py
│   │   ├── trade.py
│   │   └── report.py
│   │
│   ├── core/                       # Cross-cutting infrastructure
│   │   ├── __init__.py
│   │   ├── config.py               # Settings(BaseSettings) — single source of config
│   │   ├── security.py             # password hashing, JWT encode/decode, token helpers
│   │   ├── logging.py              # structured logging config (JSON in prod)
│   │   ├── exceptions.py           # AppError hierarchy (DomainError, NotFoundError, ...)
│   │   ├── handlers.py             # exception_handlers registered on the app
│   │   ├── middleware.py           # SecurityHeaders, RequestID, timing
│   │   └── rate_limit.py           # slowapi Limiter instance + key func
│   │
│   ├── database/
│   │   ├── __init__.py
│   │   ├── engine.py               # create_async_engine, pool config
│   │   └── session.py              # async_sessionmaker (AsyncSessionLocal)
│   │
│   ├── workers/                    # Background task runner (see §3.4)
│   │   ├── __init__.py
│   │   ├── celery_app.py           # Celery instance (or arq WorkerSettings)
│   │   └── tasks.py                # run_backtest_task — wraps engine.runner.run
│   │
│   └── utils/
│       ├── __init__.py
│       ├── datetime.py             # tz-aware helpers
│       ├── pagination.py           # offset/limit + PageMeta builder
│       └── serialization.py        # Decimal/np helpers for JSON
│
├── alembic/
│   ├── env.py                      # imports app.models + Settings.database_url
│   ├── script.py.mako
│   └── versions/
│
├── tests/
│   ├── conftest.py                 # engine, db_session, client, auth fixtures
│   ├── unit/
│   │   ├── test_engine_indicators.py
│   │   ├── test_engine_metrics.py
│   │   └── test_security.py
│   ├── integration/
│   │   ├── test_auth_api.py
│   │   ├── test_strategies_api.py
│   │   └── test_backtests_api.py
│   └── factories.py                # test data builders
│
├── alembic.ini
├── pyproject.toml                  # deps + tool config (ruff, pytest, coverage)
├── Dockerfile
├── docker-compose.yml              # api + db + redis + worker + nginx
├── .env.example
├── .dockerignore
└── nginx/
    └── nginx.conf
```

**Notes on the tree:**
- `api/deps.py` centralizes reusable `Depends()` providers so routers stay declarative.
- `api/router.py` mounts every domain router with the `/api` prefix, matching the spec's API structure.
- `services/engine/` is deliberately **framework-free** — no FastAPI, no SQLAlchemy imports. It takes plain data in and returns a plain `BacktestResult` out. This is what makes it testable in isolation and safely runnable inside a worker process.
- `models/__init__.py` re-exports all models so Alembic autogenerate and mapper configuration see the full metadata.

---

## 3. Application Setup, DI, and the Async/Sync Boundary

### 3.1 App factory + lifespan

Use a factory function (`create_app()`) plus the `lifespan` async context manager. **DECISION:** never use the deprecated `@app.on_event("startup")` hooks — `lifespan` is the current standard and is testable.

```python
# app/main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI

from app.core.config import settings
from app.core.logging import configure_logging
from app.core.handlers import register_exception_handlers
from app.core.middleware import register_middleware
from app.core.rate_limit import limiter
from app.database.engine import engine
from app.api.router import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(settings)
    # Warm pools / caches here. Schema is owned by Alembic, NOT create_all in prod.
    yield
    await engine.dispose()          # graceful shutdown of the connection pool


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs" if settings.enable_docs else None,   # disable in prod if desired
    )
    app.state.limiter = limiter
    register_middleware(app)                # CORS, security headers, request-id, slowapi
    register_exception_handlers(app)        # envelope + no stack-trace leaks
    app.include_router(api_router, prefix="/api")
    return app


app = create_app()
```

### 3.2 Settings via pydantic-settings

```python
# app/core/config.py
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Crypto Backtester API"
    app_version: str = "0.1.0"
    environment: str = "development"        # development | staging | production
    enable_docs: bool = True

    # Required — no default: app fails fast at startup if missing.
    database_url: str
    secret_key: str = Field(min_length=32)
    redis_url: str = "redis://localhost:6379/0"

    algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7

    allowed_origins: list[str] = ["http://localhost:3000"]
    rate_limit_default: str = "100/minute"

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()          # cached singleton; overridable in tests

settings = get_settings()
```

**Why `@lru_cache`:** one validated instance per process, and tests can `get_settings.cache_clear()` or override the dependency. Required fields with no default (`database_url`, `secret_key`) make the app **crash at boot** rather than fail mysteriously at request time — the "validate at boundaries, fail fast" principle.

### 3.3 Dependency injection

Consolidate providers into typed aliases so routers read cleanly (`Annotated` + `Depends`):

```python
# app/api/deps.py
from typing import Annotated, AsyncGenerator
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import AsyncSessionLocal
from app.models.user import User

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise

# ... get_current_user / get_current_active_user (JWT decode → user lookup) ...

DbDep = Annotated[AsyncSession, Depends(get_db)]
CurrentUserDep = Annotated[User, Depends(get_current_active_user)]
```

DI benefits here: swappable `get_db` in tests (in-memory SQLite), per-request session lifecycle with automatic rollback, and authorization enforced declaratively at the route signature. Keep **authentication** (`get_current_user` → 401) separate from **authorization/activation** (`get_current_active_user` → 403) so the API returns precise status codes.

### 3.4 Async vs sync — the critical decision for a backtesting workload

This is the defining architectural concern of this platform.

**The problem.** FastAPI's `async def` handlers all run on a single event loop. The web layer (accept request, query DB, serialize response) is **I/O-bound** — async is exactly right, and SQLAlchemy's async engine keeps DB calls off the critical path. But a backtest — iterate thousands of candles, compute 8 indicators, evaluate entry/exit rules, model fees/slippage, compute Sharpe/drawdown — is **CPU-bound**. Running that directly in an `async def` handler **blocks the event loop for the whole process**, freezing every concurrent request until it finishes.

**Two things you must never do:**
1. Call the CPU-bound engine directly inside an `async def` route.
2. Make the engine itself `async` — `async` does not add parallelism for CPU work; it just hands control back to the loop at `await` points, of which pure computation has none.

**The options, from simplest to most robust:**

| Approach | How it works | Good for | Limits |
|----------|--------------|----------|--------|
| **`run_in_threadpool` / `anyio.to_thread`** | FastAPI runs a sync function in a threadpool, keeping the loop free | Small/fast backtests, MVP | GIL means only one Python thread computes at a time; no cross-process scaling; work dies if the API restarts |
| **FastAPI `BackgroundTasks`** | Runs after the response is sent, **in the same process/loop** | Fire-and-forget I/O (send email, write audit) | ❌ **Not for CPU work** — still competes with request handling; no durability, no retries, no progress |
| **ARQ (async Redis queue)** | Async task queue on Redis; workers are separate processes | Async I/O jobs (market-data fetch from Binance/Bybit/OKX), light orchestration | Async-first; CPU work in an arq worker still needs a threadpool/process pool underneath |
| **Celery (process workers)** | Separate worker processes pulled from a broker (Redis); multiprocessing by default | ✅ **True CPU-bound jobs** — process isolation, real parallelism across cores, retries, result backend, rate limits | Heavier ops; no native async (fine — the engine is sync) |
| **RQ** | Simple Redis queue, sync workers | Simple sync jobs, minimal setup | Fewer features than Celery (scheduling, routing, workflows) |

**DECISION — phased:**

- **MVP / low volume:** accept the backtest request, run the engine via `run_in_threadpool`, return the result. Simplest possible thing that doesn't block the loop. The endpoint stays responsive to *other* requests; the caller waits for their own result.
- **Production (recommended target):** make `POST /api/backtests` **asynchronous at the API level** — persist a `Backtest` row with `status=queued`, enqueue a **Celery** task, and return **`202 Accepted`** with a backtest id. The client polls `GET /api/backtests/{id}` (or subscribes to updates) for `running → completed`. Backtests run in **Celery worker processes**, which use multiprocessing to spread CPU work across cores, survive API restarts, retry on failure, and can be scaled independently of the web tier.

Why Celery over ARQ here specifically: Celery was built for CPU-bound work (image processing, data crunching, report generation) and spawns separate OS processes, sidestepping the GIL. ARQ shines for async I/O-bound work (it's asyncio-native and pairs beautifully with async FastAPI) — so **use ARQ or async httpx for the market-data ingestion** (`market_data_service`), and **Celery for the backtest computation**. This split matches each tool to the workload it was designed for. If you want to avoid running two systems, Celery alone covers both at the cost of a small amount of async elegance in the data-fetch path.

**Keep the engine pure so the runner choice stays swappable:**
```python
# app/workers/tasks.py  (Celery)
from app.workers.celery_app import celery_app
from app.services.engine.runner import run          # pure, sync, framework-free

@celery_app.task(bind=True, max_retries=2)
def run_backtest_task(self, backtest_id: int) -> None:
    # open a *sync* Session here (workers are sync); load candles+strategy,
    # call engine.run(...), persist trades + report, set status=completed.
    ...
```
Because `services/engine/` imports nothing from FastAPI or the async session, the identical function runs under `run_in_threadpool` (MVP) or inside a Celery worker (prod) with no code change.

---

## 4. Config, Secrets, and Edge Security

### 4.1 Secrets & config management
- **All** configuration flows through `Settings` (§3.2). No `os.getenv` scattered in modules.
- **Dev:** `.env` (git-ignored) + a committed `.env.example` documenting every key.
- **Prod:** inject real environment variables via the container runtime / a secrets manager (Docker secrets, AWS Secrets Manager, Doppler, etc.). Never bake secrets into the image.
- `secret_key` has `min_length=32` and no default → a weak or missing key aborts startup.
- Rotate `secret_key`/DB creds outside source control; a rotation invalidates outstanding JWTs by design.

### 4.2 CORS
Lock `allow_origins` to the concrete Vercel domains (`https://app.example.com`, preview URLs) — **never** `["*"]` when `allow_credentials=True` (the browser rejects that combination anyway, and it's a real leak vector otherwise).
```python
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                   allow_credentials=True,
                   allow_methods=["GET","POST","PATCH","DELETE","OPTIONS"],
                   allow_headers=["Authorization","Content-Type"])
```

### 4.3 Rate limiting (slowapi)
`slowapi` is the battle-tested Starlette/FastAPI limiter (decorator-based, Redis-backed for multi-instance). Apply a global default and tighten hot/expensive endpoints.
```python
# app/core/rate_limit.py
from slowapi import Limiter
from slowapi.util import get_remote_address
from app.core.config import settings
limiter = Limiter(key_func=get_remote_address,
                  default_limits=[settings.rate_limit_default],
                  storage_uri=settings.redis_url)   # Redis so limits are shared across workers
```
- Register `RateLimitExceeded` → `429` via slowapi's handler.
- Stricter limits on: `POST /api/auth/login` (brute-force), `POST /api/backtests` (expensive compute). e.g. `@limiter.limit("5/minute")`.
- **Note:** behind Nginx, the client IP must come from `X-Forwarded-For` — configure the trusted-proxy/forwarded handling (Uvicorn `--proxy-headers`) or the limiter keys on Nginx's IP.

### 4.4 Security headers
Middleware that stamps precomputed constants on every response (CSP only on HTML, not JSON APIs):
```
Strict-Transport-Security: max-age=31536000; includeSubDomains; preload
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
```
Since the API returns JSON to a separate Vercel origin, a restrictive `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` is appropriate for API responses.

### 4.5 Auth specifics (spec: JWT access + refresh, hashing, email verification)
- Short-lived **access token** (~15 min) + longer **refresh token** (~7 days). Refresh rotation on use.
- Passwords hashed with **bcrypt** (`passlib`) or **argon2** — never store or log plaintext.
- Email verification token (signed, expiring) gates `is_active`; inactive users get `403`.
- Consider storing refresh tokens (or a jti denylist) in Redis so logout/rotation can revoke.

---

## 5. Error Handling, Response Envelope, Logging, Engine Integration

### 5.1 Consistent response envelope
**DECISION:** every response uses one envelope so the Next.js/TanStack-Query client has a single shape to parse.
```python
# app/schemas/common.py
class ResponseEnvelope(BaseModel, Generic[T]):
    success: bool
    data: T | None = None
    error: ErrorDetail | None = None
    meta: PageMeta | None = None          # pagination: total, page, limit
```
- Success: `{ "success": true, "data": {...}, "error": null }`
- Error:   `{ "success": false, "data": null, "error": { "code": "NOT_FOUND", "message": "..." } }`
- Paginated list endpoints populate `meta`.

### 5.2 Exception strategy
A small domain exception hierarchy in `core/exceptions.py`, translated to HTTP by handlers in `core/handlers.py`. **Services raise domain errors; routers never build error JSON by hand.**
```python
# core/exceptions.py
class AppError(Exception):
    code = "INTERNAL_ERROR"; status = 500; message = "Unexpected error"
class NotFoundError(AppError):        code = "NOT_FOUND";        status = 404
class ConflictError(AppError):        code = "CONFLICT";         status = 409
class AuthError(AppError):            code = "UNAUTHORIZED";     status = 401
class PermissionError_(AppError):     code = "FORBIDDEN";        status = 403
class ValidationError_(AppError):     code = "VALIDATION_ERROR"; status = 422
```
```python
# core/handlers.py
def register_exception_handlers(app):
    @app.exception_handler(AppError)
    async def _app_error(request, exc: AppError):
        return JSONResponse(status_code=exc.status,
            content=ResponseEnvelope(success=False,
                error=ErrorDetail(code=exc.code, message=exc.message)).model_dump())

    @app.exception_handler(Exception)                 # catch-all: log, DO NOT leak
    async def _unhandled(request, exc: Exception):
        logger.exception("unhandled", extra={"request_id": request.state.request_id})
        return JSONResponse(status_code=500,
            content=ResponseEnvelope(success=False,
                error=ErrorDetail(code="INTERNAL_ERROR", message="Internal server error")).model_dump())
```
**Rules:** never return raw exception text to clients (leaks internals); log full context server-side with a request id; keep FastAPI's `RequestValidationError` mapped into the same envelope.

### 5.3 Logging
- Structured logging (`structlog` or stdlib `logging` with a JSON formatter) — JSON in prod, human-readable in dev, driven by `settings.environment`.
- Attach a **request id** via middleware (generate/propagate `X-Request-ID`) and include it in every log line and the `error` payload for support correlation.
- Log levels: `INFO` for request lifecycle, `WARNING` for handled domain errors, `ERROR/exception` for unhandled. Never log secrets, tokens, or password fields.

### 5.4 How the backtesting engine integrates (end-to-end)

```
Client (Next.js)                    FastAPI (async, event loop)                 Worker (Celery, process)
──────────────                      ───────────────────────────                 ────────────────────────
POST /api/backtests   ───────────►  backtests router
                                      └─ BacktestService(db).enqueue():
                                           • validate strategy/asset exist
                                           • insert Backtest(status=queued)
                                           • commit
                                           • run_backtest_task.delay(id)  ──────► picks up task
      ◄── 202 {id, status:queued} ──┘                                             • sync Session
                                                                                  • load candles (historical_prices)
GET /api/backtests/{id}  ─────────► returns status/progress                       • engine.run(candles, strategy):
      ◄── {status:running}                                                          load→indicators→entry→exit
                                                                                    →fees/slippage→metrics
                                                                                  • persist trades + report row
GET /api/backtests/{id}  ─────────► BacktestService.get_result()                  • status=completed
      ◄── {status:completed, report:{sharpe, profitFactor, maxDD, winRate,...}}
GET /api/reports/{id}?format=pdf ─► ReportService renders PDF/CSV/JSON
```

Key integration points:
- The **service** owns orchestration and the DB transaction boundary; the **engine** (`services/engine/`) is a pure function of `(candles, strategy) → result`; the **worker** is the execution host that keeps CPU work off the API's event loop.
- The engine's purity means `report_service` can recompute/aggregate metrics and `test_engine_*` can assert numeric correctness (e.g., a known price series → known Sharpe) without any FastAPI machinery.
- Persist candles once (`historical_prices`, indexed on `(asset_id, timeframe, ts)`); the worker reads them with a bounded, ordered query — never load an unbounded range.

---

## 6. Deployment Topology (Docker + Uvicorn + Nginx)

```
                         Internet (HTTPS/443)
                                │
                        ┌───────▼────────┐
                        │     Nginx      │  TLS termination, HSTS, gzip,
                        │ (reverse proxy)│  X-Forwarded-* , static/limits
                        └───┬────────┬───┘
                            │        │
                   proxy_pass /api   │ (Vercel serves the Next.js frontend separately)
                            │
                     ┌──────▼───────┐        ┌──────────────┐
                     │  FastAPI     │◄──────►│  PostgreSQL  │
                     │  Uvicorn     │        └──────────────┘
                     │  (N workers) │        ┌──────────────┐
                     └──────┬───────┘◄──────►│    Redis     │◄──── broker + rate-limit store
                            │ enqueue         └──────┬───────┘
                            ▼                        │
                     ┌──────────────┐                │ pull tasks
                     │ Celery worker│◄───────────────┘
                     │ (M processes)│───────► PostgreSQL (write results)
                     └──────────────┘
```

**Process model.** In each API container run Uvicorn workers (managed by `gunicorn -k uvicorn.workers.UvicornWorker`, or `uvicorn --workers` / multiple containers behind Nginx). Rule of thumb: `workers ≈ 2 × CPU + 1` for the I/O-bound web tier. **Backtests do not run here** — they run in the separately scaled Celery worker container(s), sized to CPU cores.

**Dockerfile (sketch).** Multi-stage, non-root, slim base:
```dockerfile
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN pip install --no-cache-dir uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY app ./app
COPY alembic ./alembic alembic.ini ./
RUN adduser --disabled-password appuser && chown -R appuser /app
USER appuser
CMD ["gunicorn","app.main:app","-k","uvicorn.workers.UvicornWorker",
     "--bind","0.0.0.0:8000","--workers","4"]
```
Run migrations as a release step (`alembic upgrade head`) in an init container / entrypoint **before** starting workers — never `Base.metadata.create_all` in prod.

**Nginx (sketch).**
```nginx
server {
    listen 443 ssl http2;
    server_name api.example.com;
    ssl_certificate     /etc/letsencrypt/live/api.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.example.com/privkey.pem;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    client_max_body_size 2m;

    location /api/ {
        proxy_pass         http://api:8000;
        proxy_set_header   Host $host;
        proxy_set_header   X-Real-IP $remote_addr;
        proxy_set_header   X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;
        proxy_read_timeout 30s;
    }
}
server { listen 80; server_name api.example.com; return 301 https://$host$request_uri; }
```
Uvicorn/Gunicorn must run with `--proxy-headers` (and trusted hosts) so `X-Forwarded-For` is honored — otherwise rate limiting and logging see Nginx's IP, not the real client.

**`docker-compose.yml` services:** `nginx`, `api`, `worker` (Celery), `db` (Postgres), `redis`. Dev uses SQLite via `DATABASE_URL`; compose/prod points `DATABASE_URL` at Postgres — the only change needed thanks to SQLAlchemy + Alembic.

**SQLite→Postgres portability caveats:** avoid SQLite-only types; use `Numeric`/`DateTime(timezone=True)`; generate migrations against Postgres before release; SQLite's lax constraint enforcement can hide FK/unique bugs that Postgres will reject.

---

## 7. Testing Strategy (pytest, httpx, 80%+)

**Stack:** `pytest`, `pytest-asyncio`, `httpx.AsyncClient` with `ASGITransport` (in-process — no live server), `coverage`/`pytest-cov` gated at **80%** (per project rules).

**Test pyramid for this platform:**
1. **Unit (largest share) — the engine.** `services/engine/` is pure, so this is where correctness lives: feed a deterministic OHLCV series, assert exact indicator values (SMA/EMA/RSI/…), exact trade sequence given rules, and exact metrics (Sharpe, profit factor, max drawdown). These run in milliseconds and carry the most signal. Also unit-test `core/security` (JWT round-trip, hash verify).
2. **Integration — the API.** Spin the app in-process with an in-memory SQLite session override; exercise auth flows, ownership/authorization (user A cannot read user B's backtest), validation (422 envelope), and the queued→completed backtest lifecycle (with the task run synchronously/eagerly in tests).
3. **E2E (thin).** A couple of smoke flows (register → login → create strategy → run backtest → fetch report) against a compose stack.

**Fixture shape** (from the confirmed pattern): a session-scoped async engine, function-scoped `db_session` with rollback, a `client` fixture that overrides `get_db`, and `registered_user`/`auth_token`/`auth_client` fixtures layered on top.

```python
transport = ASGITransport(app=create_app())
async with AsyncClient(transport=transport, base_url="http://test") as ac:
    resp = await ac.post("/api/auth/login", data={...})
```

**Conventions:** AAA structure, behavior-describing test names, tests isolated (no shared mutable state), Celery run **eagerly** (`task_always_eager`) in the test config so backtest tasks execute inline and deterministically. Fix implementation, not tests, when they fail.

---

## Appendix — Dependency Rule Cheat Sheet

| Layer | May import | May NOT import |
|-------|-----------|----------------|
| `api/` | schemas, services, core, deps | another router's internals |
| `services/` | models, schemas, core, utils, engine | `api/` (routers), FastAPI request objects |
| `services/engine/` | utils, stdlib, numpy | FastAPI, SQLAlchemy session, any I/O |
| `models/` | `models/base`, core (types only) | services, api, schemas |
| `schemas/` | core (enums/types), utils | services, api, models (ORM) |
| `core/`, `database/`, `utils/` | stdlib, third-party | services, api, models |

If an import would violate this table, the logic is in the wrong layer.

---

### Sources
- [FastAPI Best Practices (zhanymkanov)](https://github.com/zhanymkanov/fastapi-best-practices)
- [FastAPI Background Tasks: Celery vs ARQ vs RQ (2026 Benchmarks & Decision Guide)](https://medium.com/@rameshkannanyt0078/fastapi-background-tasks-celery-vs-arq-vs-rq-2026-benchmarks-decision-guide-f99598aa21eb)
- [Managing Background Tasks in FastAPI: BackgroundTasks vs ARQ + Redis](https://davidmuraya.com/blog/fastapi-background-tasks-arq-vs-built-in/)
- [FastAPI Production-Ready Patterns for 2025 (orchestrator.dev)](https://orchestrator.dev/blog/2025-1-30-fastapi-production-patterns/)
- [slowapi — rate limiter for Starlette and FastAPI](https://github.com/laurentS/slowapi)
- [FastAPI Security Headers That Don't Slow You Down](https://medium.com/@Nexumo_/fastapi-security-headers-that-dont-slow-you-down-7c8ac864a5ee)
- [How to Secure FastAPI Applications Against OWASP Top 10](https://oneuptime.com/blog/post/2025-01-06-fastapi-owasp-security/view)
- [FastAPI Security (official docs)](https://fastapi.tiangolo.com/tutorial/security/)
</content>
</invoke>

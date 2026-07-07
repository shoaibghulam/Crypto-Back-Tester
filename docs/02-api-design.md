# API Design Reference — Crypto Backtesting Platform

> **Stack:** FastAPI · Pydantic v2 · SQLAlchemy 2.x · JWT (access + refresh) · Alembic · SQLite (dev) → PostgreSQL (prod)
> **Auto docs:** Swagger UI at `/docs`, ReDoc at `/redoc`, OpenAPI JSON at `/openapi.json`
> **API prefix / versioning:** all routes are mounted under `/api/v1`. The tables below omit the `/api/v1` prefix for brevity (e.g. `/auth/login` = `POST /api/v1/auth/login`).
> **Last verified:** 2026-07-07 against current FastAPI + Pydantic v2 guidance (see [Appendix C — Sources](#appendix-c--sources)).

This document is the authoritative contract for the backend REST API. It defines every endpoint, the auth model, schema conventions, the response envelope, the async backtest job lifecycle, and error semantics.

---

## Table of Contents

1. [Conventions & Cross-Cutting Rules](#1-conventions--cross-cutting-rules)
2. [Response Envelope & Pagination](#2-response-envelope--pagination)
3. [JWT Authentication & Authorization](#3-jwt-authentication--authorization)
4. [Pydantic v2 Schema Conventions](#4-pydantic-v2-schema-conventions)
5. [Endpoint Reference](#5-endpoint-reference)
   - [5.1 `/auth`](#51-apiauth)
   - [5.2 `/users`](#52-apiusers)
   - [5.3 `/strategies`](#53-apistrategies)
   - [5.4 `/backtests`](#54-apibacktests)
   - [5.5 `/reports`](#55-apireports)
   - [5.6 `/assets`](#56-apiassets)
   - [5.7 `/indicators`](#57-apiindicators)
6. [Backtest Async Job Lifecycle](#6-backtest-async-job-lifecycle)
7. [Error Handling, Validation (422) & Rate Limiting (429)](#7-error-handling-validation-422--rate-limiting-429)
8. [Worked Examples (Request/Response JSON)](#8-worked-examples)
9. [Appendices](#appendices)

---

## 1. Conventions & Cross-Cutting Rules

| Concern | Decision |
|---|---|
| Base path | `/api/v1` |
| Content type | `application/json` for all request/response bodies except the OAuth2 token endpoint (`application/x-www-form-urlencoded`) and file exports (binary). |
| Naming | Resource paths are plural nouns (`/strategies`). Fields are `snake_case`. |
| IDs | UUID v4 strings (`"9d2c…"`). Never expose sequential integer PKs externally. |
| Timestamps | ISO 8601 UTC with `Z` suffix (`2026-07-07T10:30:00Z`). |
| Auth transport | `Authorization: Bearer <access_token>` header. Refresh token delivered/accepted as an **HttpOnly, Secure, SameSite=Strict cookie** (preferred) or JSON body for non-browser clients. |
| Idempotency | `POST /backtests` accepts optional `Idempotency-Key` header to avoid duplicate job creation on retry. |
| Pagination | Cursor-less offset pagination via `page` + `limit` query params (see §2). |
| Sorting/filtering | `sort=field:asc|desc`, plus resource-specific filters documented per endpoint. |
| CORS | Locked to the Vercel frontend origin(s); credentials allowed for cookie-based refresh. |
| Security headers | HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` applied via middleware. |

**Roles:** `user` (default), `admin`. `admin` unlocks the Admin Panel endpoints and cross-user reads. Roles are carried as JWT scopes/claims and enforced with FastAPI dependencies (§3.5).

---

## 2. Response Envelope & Pagination

### 2.1 Envelope

Every JSON response — success or error — uses a single consistent envelope. This keeps the frontend's Axios/TanStack Query layer uniform.

**Success:**

```json
{
  "success": true,
  "data": { "...": "resource or list payload" },
  "error": null,
  "meta": { "request_id": "req_01J...", "timestamp": "2026-07-07T10:30:00Z" }
}
```

**Error:**

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "INVALID_CREDENTIALS",
    "message": "Email or password is incorrect.",
    "details": []
  },
  "meta": { "request_id": "req_01J...", "timestamp": "2026-07-07T10:30:00Z" }
}
```

Pydantic generic envelope:

```python
from typing import Generic, TypeVar, Optional
from pydantic import BaseModel, ConfigDict

T = TypeVar("T")

class ErrorDetail(BaseModel):
    field: str | None = None
    message: str

class ApiError(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []

class Meta(BaseModel):
    request_id: str
    timestamp: str

class Envelope(BaseModel, Generic[T]):
    model_config = ConfigDict(from_attributes=True)
    success: bool
    data: Optional[T] = None
    error: ApiError | None = None
    meta: Meta
```

> **Note on `response_model`:** endpoints declare `response_model=Envelope[StrategyRead]` etc. so Swagger renders accurate schemas. A small helper (`ok(data)` / `fail(code, msg)`) builds the envelope; a global exception handler wraps all errors into the same shape.

### 2.2 Pagination (list endpoints)

**Query params:** `page` (int ≥ 1, default 1), `limit` (int 1–100, default 20), optional `sort`.

**Paginated payload** — `data` holds the array, pagination lives in `meta`:

```json
{
  "success": true,
  "data": [ { "id": "…" }, { "id": "…" } ],
  "error": null,
  "meta": {
    "request_id": "req_01J...",
    "timestamp": "2026-07-07T10:30:00Z",
    "pagination": {
      "page": 1,
      "limit": 20,
      "total_items": 137,
      "total_pages": 7,
      "has_next": true,
      "has_prev": false
    }
  }
}
```

```python
class Pagination(BaseModel):
    page: int
    limit: int
    total_items: int
    total_pages: int
    has_next: bool
    has_prev: bool

class PageParams(BaseModel):
    page: int = Field(1, ge=1)
    limit: int = Field(20, ge=1, le=100)
```

---

## 3. JWT Authentication & Authorization

### 3.1 Token model (dual-token)

| Token | TTL | Storage (browser) | Purpose | Claims |
|---|---|---|---|---|
| **Access** | 15 min | In-memory (JS variable / TanStack Query cache) | Authorize every API call | `sub` (user id), `type: "access"`, `role`, `scopes`, `exp`, `iat`, `jti` |
| **Refresh** | 7 days (rotating) | **HttpOnly, Secure, SameSite=Strict cookie** | Mint new access tokens | `sub`, `type: "refresh"`, `exp`, `iat`, `jti`, `family` |

- **Algorithm:** HS256 for single-service dev; RS256/EdDSA recommended for production (public-key verification, easier rotation). `SECRET_KEY`/keypair from env or secret manager — never hardcoded.
- **Access tokens are never persisted server-side** (stateless verification).
- **Refresh tokens are persisted** (hashed) in a `refresh_tokens` table so they can be rotated and revoked.

### 3.2 Refresh token rotation & reuse detection

1. On login, issue an access token + a refresh token with a new `jti` and a `family` id. Store `hash(refresh_jti)` server-side with `revoked=false`.
2. On `POST /auth/refresh`, validate the presented refresh token, **revoke the old `jti`**, and issue a brand-new refresh token in the same `family` (rotation).
3. **Reuse detection:** if a refresh token that is already `revoked` is presented, treat it as theft → revoke the **entire family** and force re-login. This is the critical hardening step over naive refresh.
4. `POST /auth/logout` revokes the current refresh `jti` (and optionally the whole family) and clears the cookie.

### 3.3 Password hashing

- **Preferred (current FastAPI guidance):** `pwdlib` with **Argon2id** — `PasswordHash.recommended()`.
- **Also acceptable / widely deployed:** `passlib[bcrypt]` with bcrypt (cost ≥ 12).
- Always compare against a dummy hash on unknown users to avoid user-enumeration timing side channels.

```python
from pwdlib import PasswordHash
password_hash = PasswordHash.recommended()   # Argon2id
def hash_pw(p: str) -> str: return password_hash.hash(p)
def verify_pw(p: str, h: str) -> bool: return password_hash.verify(p, h)
```

### 3.4 Email verification flow

1. `POST /auth/register` creates the user with `is_verified=false, is_active=false` and emails a signed, single-use, time-limited (e.g. 24h) verification token (a JWT with `type: "email_verify"` or a random token stored hashed).
2. Frontend calls `POST /auth/verify-email` with the token → sets `is_verified=true, is_active=true`.
3. Login is rejected with `403 EMAIL_NOT_VERIFIED` until verified.
4. `POST /auth/resend-verification` re-issues the token (rate-limited).

### 3.5 Protecting routes with dependencies

`OAuth2PasswordBearer` extracts the bearer token; `get_current_user` decodes/validates it; role/scope dependencies gate protected and admin routes.

```python
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
import jwt  # PyJWT
from jwt.exceptions import InvalidTokenError

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

async def get_current_user(token: str = Depends(oauth2_scheme),
                           db=Depends(get_db)) -> User:
    cred_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access":
            raise cred_exc
        user_id = payload.get("sub")
        if user_id is None:
            raise cred_exc
    except InvalidTokenError:
        raise cred_exc
    user = await users_repo.get(db, user_id)
    if user is None or not user.is_active:
        raise cred_exc
    return user

async def get_current_active_verified_user(
    user: User = Depends(get_current_user)) -> User:
    if not user.is_verified:
        raise HTTPException(403, "Email not verified")
    return user

def require_role(*roles: str):
    async def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return user
    return checker

require_admin = require_role("admin")
```

Usage in routes:

```python
@router.get("/users", dependencies=[Depends(require_admin)])          # admin only
@router.get("/strategies")                                            # any authed user
async def list_strategies(user: User = Depends(get_current_active_verified_user)): ...
```

---

## 4. Pydantic v2 Schema Conventions

### 4.1 The four-schema pattern

For each resource, separate concerns to avoid over-posting and to keep the DB shape hidden:

| Schema | Direction | Notes |
|---|---|---|
| `XxxCreate` | Request (POST) | Client-supplied fields only. No `id`, no server timestamps. |
| `XxxUpdate` | Request (PATCH/PUT) | All fields `Optional` for partial update; `model_dump(exclude_unset=True)`. |
| `XxxRead` | Response | Public shape. `ConfigDict(from_attributes=True)` to serialize ORM rows directly. |
| `XxxInDB` | Internal | Extends `Read` with sensitive/internal fields (e.g. `hashed_password`). **Never** returned. |

```python
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from datetime import datetime

class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # v2 replacement for orm_mode

class UserBase(ORMModel):
    email: EmailStr
    full_name: str | None = Field(None, max_length=120)

class UserCreate(BaseModel):
    email: EmailStr
    full_name: str | None = None
    password: str = Field(min_length=8, max_length=128)

class UserUpdate(BaseModel):
    full_name: str | None = None
    password: str | None = Field(None, min_length=8, max_length=128)

class UserRead(UserBase):
    id: str
    role: str
    is_verified: bool
    is_active: bool
    created_at: datetime

class UserInDB(UserRead):
    hashed_password: str   # internal only, never serialized to clients
```

Recommended base config for strict, predictable APIs: `ConfigDict(from_attributes=True, populate_by_name=True, str_strip_whitespace=True)`. Use `extra="forbid"` on **request** schemas to reject unknown keys (fail fast); keep response schemas permissive.

### 4.2 Strategy definition validation (entry/exit rules + indicator params)

Strategies carry a structured, validated definition. Indicator params are validated per indicator type via a discriminated union.

```python
from typing import Literal, Annotated, Union
from pydantic import BaseModel, Field, field_validator, model_validator

Timeframe = Literal["1m", "5m", "15m", "1h", "4h", "1d"]

class SMAParams(BaseModel):
    indicator: Literal["SMA"] = "SMA"
    period: int = Field(ge=1, le=500)
    source: Literal["open","high","low","close"] = "close"

class RSIParams(BaseModel):
    indicator: Literal["RSI"] = "RSI"
    period: int = Field(14, ge=2, le=200)

class MACDParams(BaseModel):
    indicator: Literal["MACD"] = "MACD"
    fast: int = Field(12, ge=1); slow: int = Field(26, ge=1); signal: int = Field(9, ge=1)
    @model_validator(mode="after")
    def _fast_lt_slow(self):
        if self.fast >= self.slow:
            raise ValueError("MACD fast period must be < slow period")
        return self

class BollingerParams(BaseModel):
    indicator: Literal["BBANDS"] = "BBANDS"
    period: int = Field(20, ge=2); std_dev: float = Field(2.0, gt=0, le=5)

# Discriminated union — Pydantic picks the model by the `indicator` tag
IndicatorConfig = Annotated[
    Union[SMAParams, RSIParams, MACDParams, BollingerParams],
    Field(discriminator="indicator"),
]

class Condition(BaseModel):
    """e.g. RSI(14) crosses_below 30"""
    left: str                      # indicator ref id, e.g. "rsi_1", or a price field
    operator: Literal["gt","lt","gte","lte","crosses_above","crosses_below","eq"]
    right: float | str             # constant or another indicator ref id

class StrategyRules(BaseModel):
    indicators: list[IndicatorConfig] = Field(min_length=1)
    entry: list[Condition] = Field(min_length=1)     # ANDed together
    exit: list[Condition] = Field(min_length=1)
    position_size_pct: float = Field(100, gt=0, le=100)
    stop_loss_pct: float | None = Field(None, gt=0, le=100)
    take_profit_pct: float | None = Field(None, gt=0)

class StrategyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(None, max_length=2000)
    asset_symbol: str          # e.g. "BTCUSDT"
    timeframe: Timeframe
    rules: StrategyRules
```

Invalid params (e.g. `MACD fast >= slow`, or an unknown `indicator` tag) automatically produce a structured **422** (§7).

---

## 5. Endpoint Reference

Legend — **Auth**: `No` = public · `User` = any verified user · `Owner` = must own the resource · `Admin` = admin role. All success responses are wrapped in the envelope (§2); the "Response schema" column names the `data` payload type.

### 5.1 `/api/auth`

| Method | Path | Purpose | Auth | Request body | Response `data` | Status codes |
|---|---|---|---|---|---|---|
| POST | `/auth/register` | Create account, send verification email | No | `UserCreate` | `UserRead` | 201, 409 (email exists), 422 |
| POST | `/auth/login` | OAuth2 password flow; returns tokens | No | `OAuth2PasswordRequestForm` (`username`=email, `password`) — form-encoded | `TokenPair` | 200, 401, 403 (unverified), 429 |
| POST | `/auth/refresh` | Rotate refresh token, issue new access token | Refresh cookie/body | `RefreshRequest` (optional; cookie preferred) | `TokenPair` | 200, 401 (invalid/reused → family revoked) |
| POST | `/auth/logout` | Revoke current refresh token/family, clear cookie | User | none | `null` | 204, 401 |
| POST | `/auth/verify-email` | Confirm email with signed token | No | `VerifyEmailRequest` `{token}` | `UserRead` | 200, 400 (invalid/expired), 409 (already verified) |
| POST | `/auth/resend-verification` | Re-send verification email | No | `{email}` | `null` | 202, 404, 429 |
| POST | `/auth/forgot-password` | Send password-reset email | No | `{email}` | `null` | 202, 429 |
| POST | `/auth/reset-password` | Set new password via reset token | No | `{token, new_password}` | `null` | 200, 400, 422 |
| GET | `/auth/me` | Current authenticated user profile | User | none | `UserRead` | 200, 401 |

**Token schemas:**

```python
class TokenPair(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int            # access token TTL seconds, e.g. 900
    # refresh_token returned in body only for non-browser clients; browsers get HttpOnly cookie

class RefreshRequest(BaseModel):
    refresh_token: str | None = None   # falls back to cookie
```

> `/auth/me` is duplicated as `/users/me` for convenience; both resolve to the same handler.

### 5.2 `/api/users`

| Method | Path | Purpose | Auth | Request body | Response `data` | Status codes |
|---|---|---|---|---|---|---|
| GET | `/users/me` | Get own profile | User | none | `UserRead` | 200, 401 |
| PATCH | `/users/me` | Update own profile (name, password) | User | `UserUpdate` | `UserRead` | 200, 401, 422 |
| DELETE | `/users/me` | Delete/deactivate own account | User | none | `null` | 204, 401 |
| GET | `/users/me/subscription` | Current subscription/plan | User | none | `SubscriptionRead` | 200, 401 |
| GET | `/users` | List all users (admin panel) | Admin | — (query: `page,limit,sort,role,q`) | `UserRead[]` (paginated) | 200, 401, 403 |
| GET | `/users/{user_id}` | Get any user | Admin | none | `UserRead` | 200, 403, 404 |
| PATCH | `/users/{user_id}` | Update role / activate / deactivate | Admin | `AdminUserUpdate` `{role?, is_active?}` | `UserRead` | 200, 403, 404, 422 |
| DELETE | `/users/{user_id}` | Remove a user | Admin | none | `null` | 204, 403, 404 |

### 5.3 `/api/strategies`

CRUD, scoped to the owner (admins may read any).

| Method | Path | Purpose | Auth | Request body | Response `data` | Status codes |
|---|---|---|---|---|---|---|
| GET | `/strategies` | List caller's strategies | User | query: `page,limit,sort,timeframe,asset_symbol,q` | `StrategyRead[]` (paginated) | 200, 401 |
| POST | `/strategies` | Create a strategy | User | `StrategyCreate` | `StrategyRead` | 201, 401, 422 |
| GET | `/strategies/{id}` | Get one strategy | Owner/Admin | none | `StrategyRead` | 200, 401, 403, 404 |
| PUT | `/strategies/{id}` | Replace a strategy | Owner | `StrategyCreate` | `StrategyRead` | 200, 403, 404, 422 |
| PATCH | `/strategies/{id}` | Partial update | Owner | `StrategyUpdate` | `StrategyRead` | 200, 403, 404, 422 |
| DELETE | `/strategies/{id}` | Delete a strategy | Owner | none | `null` | 204, 403, 404 |
| POST | `/strategies/{id}/validate` | Dry-run validate rules without saving | User | `StrategyRules` | `ValidationResult` `{valid, warnings[]}` | 200, 422 |
| POST | `/strategies/{id}/duplicate` | Clone an existing strategy | Owner | none | `StrategyRead` | 201, 403, 404 |

```python
class StrategyRead(ORMModel):
    id: str
    owner_id: str
    name: str
    description: str | None
    asset_symbol: str
    timeframe: Timeframe
    rules: StrategyRules
    created_at: datetime
    updated_at: datetime

class StrategyUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    asset_symbol: str | None = None
    timeframe: Timeframe | None = None
    rules: StrategyRules | None = None
```

### 5.4 `/api/backtests`

Backtests are **async jobs** (§6). `POST` enqueues and returns immediately with a job id + `queued` status.

| Method | Path | Purpose | Auth | Request body | Response `data` | Status codes |
|---|---|---|---|---|---|---|
| POST | `/backtests` | Create & enqueue a backtest run | User | `BacktestCreate` | `BacktestJob` (status `queued`) | 202 (Accepted), 401, 422 |
| GET | `/backtests` | List caller's backtests | User | query: `page,limit,sort,status,strategy_id` | `BacktestJob[]` (paginated) | 200, 401 |
| GET | `/backtests/{id}` | Get a backtest (job + summary) | Owner/Admin | none | `BacktestJob` | 200, 403, 404 |
| GET | `/backtests/{id}/status` | Lightweight status/progress poll | Owner | none | `BacktestStatus` `{status, progress, message}` | 200, 403, 404 |
| GET | `/backtests/{id}/results` | Full results (metrics, equity curve, trades) | Owner | query: `include=trades,equity,drawdown` | `BacktestResult` | 200, 403, 404, 409 (not complete) |
| GET | `/backtests/{id}/trades` | Paginated trade list | Owner | query: `page,limit` | `Trade[]` (paginated) | 200, 403, 404, 409 |
| POST | `/backtests/{id}/cancel` | Cancel a queued/running job | Owner | none | `BacktestJob` (status `cancelled`) | 200, 403, 404, 409 |
| DELETE | `/backtests/{id}` | Delete a backtest and its results | Owner | none | `null` | 204, 403, 404 |
| WS | `/backtests/{id}/ws` | WebSocket live progress + completion push | Owner (token in query/subprotocol) | — | stream of `BacktestStatus` / `BacktestResult` | 101, 4401 (auth), 4404 |

```python
class BacktestCreate(BaseModel):
    strategy_id: str
    start_date: datetime
    end_date: datetime
    initial_capital: float = Field(10_000, gt=0)
    fee_pct: float = Field(0.1, ge=0, le=5)        # taker/maker fee %
    slippage_pct: float = Field(0.05, ge=0, le=5)
    @model_validator(mode="after")
    def _range(self):
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self

class BacktestJob(ORMModel):
    id: str
    strategy_id: str
    owner_id: str
    status: Literal["queued","running","completed","failed","cancelled"]
    progress: float                 # 0.0–1.0
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None
    summary: "BacktestSummary | None"   # populated when completed

class BacktestSummary(BaseModel):
    total_return_pct: float
    net_profit: float
    win_rate: float
    profit_factor: float
    sharpe_ratio: float
    max_drawdown_pct: float
    total_trades: int
```

### 5.5 `/api/reports`

Reports are derived views over completed backtests, plus export.

| Method | Path | Purpose | Auth | Request body | Response `data` | Status codes |
|---|---|---|---|---|---|---|
| GET | `/reports` | List caller's reports | User | query: `page,limit,sort` | `ReportRead[]` (paginated) | 200, 401 |
| GET | `/reports/{backtest_id}` | Full report (all metrics) | Owner/Admin | none | `ReportRead` | 200, 403, 404, 409 (backtest not complete) |
| GET | `/reports/{backtest_id}/export` | Export report | Owner | query: `format=pdf\|csv\|json` (default `json`) | binary/JSON file | 200, 403, 404, 409, 422 (bad format) |

- `format=json` → `application/json` (envelope not applied to the file body; raw report object). `Content-Disposition: attachment`.
- `format=csv` → `text/csv`; trades + summary flattened.
- `format=pdf` → `application/pdf`; rendered report with charts (equity curve, drawdown). Generated server-side; for large reports the export itself may be an async job returning a `download_url` (see note).

```python
class ReportRead(BaseModel):
    backtest_id: str
    strategy_name: str
    asset_symbol: str
    timeframe: Timeframe
    period: dict            # {"start": ..., "end": ...}
    metrics: dict           # total_return, net_profit, win_rate, loss_rate,
                            # sharpe_ratio, profit_factor, max_drawdown, avg_trade, num_trades
    equity_curve: list[dict]     # [{t, equity}]
    drawdown_curve: list[dict]   # [{t, dd_pct}]
    generated_at: datetime
```

> **Large PDF exports:** if generation is slow, `GET .../export?format=pdf` returns `202` with `{ "export_id", "status": "processing" }`; poll `GET /reports/exports/{export_id}` until `ready`, then download from the returned `download_url` (short-lived signed URL).

### 5.6 `/api/assets`

Read-only reference data (public catalog; historical data may require auth).

| Method | Path | Purpose | Auth | Request body | Response `data` | Status codes |
|---|---|---|---|---|---|---|
| GET | `/assets` | List tradable assets | No | query: `page,limit,exchange,q` | `AssetRead[]` (paginated) | 200 |
| GET | `/assets/{symbol}` | Get one asset | No | none | `AssetRead` | 200, 404 |
| GET | `/assets/{symbol}/timeframes` | Supported timeframes for asset | No | none | `string[]` (`["1m","5m",…]`) | 200, 404 |
| GET | `/assets/{symbol}/candles` | OHLCV history | User | query: `timeframe`(req), `start`, `end`, `limit`(≤1000) | `Candle[]` | 200, 401, 404, 422 |

```python
class AssetRead(BaseModel):
    symbol: str            # "BTCUSDT"
    base: str              # "BTC"
    quote: str             # "USDT"
    exchange: Literal["binance","bybit","okx"]
    timeframes: list[Timeframe]
    is_active: bool

class Candle(BaseModel):
    t: datetime            # open time
    o: float; h: float; l: float; c: float; v: float
```

### 5.7 `/api/indicators`

Catalog of available indicators and their parameter schemas (drives the Strategy Builder UI).

| Method | Path | Purpose | Auth | Request body | Response `data` | Status codes |
|---|---|---|---|---|---|---|
| GET | `/indicators` | List available indicators + param specs | No | none | `IndicatorSpec[]` | 200 |
| GET | `/indicators/{key}` | Param spec for one indicator | No | none | `IndicatorSpec` | 200, 404 |
| POST | `/indicators/{key}/preview` | Compute indicator values over a range (for chart overlay) | User | `{asset_symbol, timeframe, start, end, params}` | `IndicatorSeries` | 200, 401, 404, 422 |

Supported indicators: **SMA, EMA, RSI, MACD, Bollinger Bands (BBANDS), ATR, VWAP, Stochastic RSI (STOCHRSI)**.

```python
class ParamSpec(BaseModel):
    name: str
    type: Literal["int","float","enum"]
    default: float | int | str
    min: float | None = None
    max: float | None = None
    choices: list[str] | None = None

class IndicatorSpec(BaseModel):
    key: str               # "RSI"
    label: str             # "Relative Strength Index"
    category: Literal["trend","momentum","volatility","volume"]
    params: list[ParamSpec]
    outputs: list[str]     # e.g. ["macd","signal","hist"]

class IndicatorSeries(BaseModel):
    key: str
    params: dict
    values: list[dict]     # [{t, value} | {t, macd, signal, hist}]
```

---

## 6. Backtest Async Job Lifecycle

Running a backtest can take seconds to minutes (loading candles, computing indicators, simulating trades). It must not block the request. The API follows the standard **enqueue → poll/subscribe → fetch results** pattern.

### 6.1 Flow

```
POST /backtests
  → validate input, create Backtest row (status=queued), enqueue job
  → 202 Accepted { id, status: "queued", progress: 0.0 }

Worker (background task / task queue e.g. Celery/ARQ/RQ)
  → status=running, emit progress 0.0 → 1.0
  → on success: persist results, status=completed, summary populated
  → on error:   status=failed, error message set

Client obtains results by EITHER:
  (a) Polling:   GET /backtests/{id}/status  every ~2s until terminal
                 then GET /backtests/{id}/results
  (b) WebSocket: connect /backtests/{id}/ws → receive progress frames,
                 then a final completed frame carrying the summary
```

### 6.2 Lifecycle states

| State | Meaning | Transitions to |
|---|---|---|
| `queued` | Accepted, waiting for a worker | `running`, `cancelled` |
| `running` | Worker executing; `progress` increases 0→1 | `completed`, `failed`, `cancelled` |
| `completed` | Finished OK; results & summary available | (terminal) |
| `failed` | Errored; `error` field explains why | (terminal) |
| `cancelled` | Cancelled by owner before completion | (terminal) |

- **Terminal states** are `completed`, `failed`, `cancelled`.
- `GET /results` returns **409 `BACKTEST_NOT_COMPLETE`** if the job is not `completed`.
- **Idempotency:** an `Idempotency-Key` header on `POST /backtests` returns the existing job instead of creating a duplicate.
- **Recommendation:** poll `GET /status` (cheap payload) rather than `GET /{id}` (heavier). Prefer the WebSocket in the Backtesting page for live progress; fall back to polling if the socket drops.

### 6.3 Why 202 + polling/WebSocket (not synchronous)

Keeps request latency low and worker pool decoupled from HTTP timeouts; horizontally scalable; resilient to client disconnects; matches Core Web Vitals goals for the frontend.

---

## 7. Error Handling, Validation (422) & Rate Limiting (429)

### 7.1 Error envelope & codes

All errors use the envelope in §2.1 with a stable machine-readable `code`. A global FastAPI exception handler converts `HTTPException`, `RequestValidationError`, and unhandled exceptions into this shape.

| HTTP | `error.code` (examples) | When |
|---|---|---|
| 400 | `BAD_REQUEST`, `INVALID_TOKEN` | Malformed request / bad verification token |
| 401 | `UNAUTHENTICATED`, `INVALID_CREDENTIALS`, `TOKEN_EXPIRED` | Missing/invalid/expired auth |
| 403 | `FORBIDDEN`, `EMAIL_NOT_VERIFIED`, `INSUFFICIENT_ROLE` | Authed but not allowed |
| 404 | `NOT_FOUND` | Resource missing or not owned (to avoid leaking existence) |
| 409 | `CONFLICT`, `EMAIL_EXISTS`, `BACKTEST_NOT_COMPLETE` | State conflict |
| 422 | `VALIDATION_ERROR` | Body/query failed Pydantic validation |
| 429 | `RATE_LIMITED` | Too many requests |
| 500 | `INTERNAL_ERROR` | Unhandled; message is generic, details logged server-side only |
| 503 | `SERVICE_UNAVAILABLE` | Dependency (market data source) down |

### 7.2 Validation errors (422)

FastAPI raises `RequestValidationError` for Pydantic failures. It is remapped into the envelope with per-field details:

```json
{
  "success": false,
  "data": null,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed.",
    "details": [
      { "field": "rules.entry.0.operator", "message": "Input should be one of gt, lt, gte, lte, crosses_above, crosses_below, eq" },
      { "field": "initial_capital", "message": "Input should be greater than 0" }
    ]
  },
  "meta": { "request_id": "req_01J...", "timestamp": "2026-07-07T10:30:00Z" }
}
```

### 7.3 Rate limiting (429)

- Applied via middleware (e.g. `slowapi`/Redis token bucket). Stricter limits on auth endpoints (login, register, resend-verification, forgot-password) to blunt brute force.
- Suggested defaults: auth endpoints `5/min` per IP+account; general API `120/min` per user; backtest creation `10/min` per user.
- **Response headers:** `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, and `Retry-After` on a 429.

```json
{
  "success": false,
  "data": null,
  "error": { "code": "RATE_LIMITED", "message": "Too many requests. Retry after 30s.", "details": [] },
  "meta": { "request_id": "req_01J...", "timestamp": "2026-07-07T10:30:00Z" }
}
```

---

## 8. Worked Examples

### 8.1 Login — `POST /api/v1/auth/login`

**Request** (OAuth2 password flow — form-encoded):

```http
POST /api/v1/auth/login HTTP/1.1
Content-Type: application/x-www-form-urlencoded

username=trader%40example.com&password=S3curePass%21
```

**Response `200`** (access token in body; refresh token set as HttpOnly cookie):

```http
HTTP/1.1 200 OK
Set-Cookie: refresh_token=eyJhbGci...; HttpOnly; Secure; SameSite=Strict; Path=/api/v1/auth; Max-Age=604800
```
```json
{
  "success": true,
  "data": {
    "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiI5ZDJj...",
    "token_type": "bearer",
    "expires_in": 900
  },
  "error": null,
  "meta": { "request_id": "req_01JABCXYZ", "timestamp": "2026-07-07T10:30:00Z" }
}
```

**Failure `401`:**

```json
{
  "success": false,
  "data": null,
  "error": { "code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect.", "details": [] },
  "meta": { "request_id": "req_01JABCXYZ", "timestamp": "2026-07-07T10:30:01Z" }
}
```

### 8.2 Create strategy — `POST /api/v1/strategies`

**Request:**

```http
POST /api/v1/strategies HTTP/1.1
Authorization: Bearer eyJhbGci...
Content-Type: application/json
```
```json
{
  "name": "RSI Mean Reversion",
  "description": "Buy oversold, sell overbought on 1h BTC.",
  "asset_symbol": "BTCUSDT",
  "timeframe": "1h",
  "rules": {
    "indicators": [
      { "indicator": "RSI", "period": 14 }
    ],
    "entry": [
      { "left": "rsi_1", "operator": "crosses_below", "right": 30 }
    ],
    "exit": [
      { "left": "rsi_1", "operator": "crosses_above", "right": 70 }
    ],
    "position_size_pct": 50,
    "stop_loss_pct": 5,
    "take_profit_pct": 12
  }
}
```

**Response `201`:**

```json
{
  "success": true,
  "data": {
    "id": "str_9d2c4f10-1a2b-4c3d-9e8f-aabbccddeeff",
    "owner_id": "usr_1122...",
    "name": "RSI Mean Reversion",
    "description": "Buy oversold, sell overbought on 1h BTC.",
    "asset_symbol": "BTCUSDT",
    "timeframe": "1h",
    "rules": {
      "indicators": [{ "indicator": "RSI", "period": 14 }],
      "entry": [{ "left": "rsi_1", "operator": "crosses_below", "right": 30 }],
      "exit": [{ "left": "rsi_1", "operator": "crosses_above", "right": 70 }],
      "position_size_pct": 50,
      "stop_loss_pct": 5,
      "take_profit_pct": 12
    },
    "created_at": "2026-07-07T10:31:00Z",
    "updated_at": "2026-07-07T10:31:00Z"
  },
  "error": null,
  "meta": { "request_id": "req_01JABD001", "timestamp": "2026-07-07T10:31:00Z" }
}
```

### 8.3 Run backtest — `POST /api/v1/backtests`

**Request:**

```http
POST /api/v1/backtests HTTP/1.1
Authorization: Bearer eyJhbGci...
Idempotency-Key: c0ffee-2026-07-07-run1
Content-Type: application/json
```
```json
{
  "strategy_id": "str_9d2c4f10-1a2b-4c3d-9e8f-aabbccddeeff",
  "start_date": "2024-01-01T00:00:00Z",
  "end_date": "2024-12-31T23:59:59Z",
  "initial_capital": 10000,
  "fee_pct": 0.1,
  "slippage_pct": 0.05
}
```

**Response `202 Accepted`:**

```json
{
  "success": true,
  "data": {
    "id": "bt_7f3a9b22-4d5e-6f70-8a9b-c0d1e2f30415",
    "strategy_id": "str_9d2c4f10-1a2b-4c3d-9e8f-aabbccddeeff",
    "owner_id": "usr_1122...",
    "status": "queued",
    "progress": 0.0,
    "created_at": "2026-07-07T10:32:00Z",
    "started_at": null,
    "finished_at": null,
    "error": null,
    "summary": null
  },
  "error": null,
  "meta": { "request_id": "req_01JABD100", "timestamp": "2026-07-07T10:32:00Z" }
}
```

**Poll — `GET /api/v1/backtests/bt_7f3a.../status` → `200`:**

```json
{
  "success": true,
  "data": { "status": "running", "progress": 0.62, "message": "Simulating trades (2024-08)" },
  "error": null,
  "meta": { "request_id": "req_01JABD140", "timestamp": "2026-07-07T10:32:05Z" }
}
```

### 8.4 Get report — `GET /api/v1/reports/bt_7f3a...`

**Response `200`:**

```json
{
  "success": true,
  "data": {
    "backtest_id": "bt_7f3a9b22-4d5e-6f70-8a9b-c0d1e2f30415",
    "strategy_name": "RSI Mean Reversion",
    "asset_symbol": "BTCUSDT",
    "timeframe": "1h",
    "period": { "start": "2024-01-01T00:00:00Z", "end": "2024-12-31T23:59:59Z" },
    "metrics": {
      "total_return_pct": 34.8,
      "net_profit": 3480.12,
      "win_rate": 0.58,
      "loss_rate": 0.42,
      "sharpe_ratio": 1.72,
      "profit_factor": 1.94,
      "max_drawdown_pct": 12.4,
      "avg_trade": 27.6,
      "num_trades": 126
    },
    "equity_curve": [
      { "t": "2024-01-01T00:00:00Z", "equity": 10000.0 },
      { "t": "2024-06-30T00:00:00Z", "equity": 11840.5 },
      { "t": "2024-12-31T23:59:59Z", "equity": 13480.12 }
    ],
    "drawdown_curve": [
      { "t": "2024-03-11T00:00:00Z", "dd_pct": -12.4 }
    ],
    "generated_at": "2026-07-07T10:33:10Z"
  },
  "error": null,
  "meta": { "request_id": "req_01JABD200", "timestamp": "2026-07-07T10:33:10Z" }
}
```

**Export — `GET /api/v1/reports/bt_7f3a.../export?format=csv` → `200`:**

```http
HTTP/1.1 200 OK
Content-Type: text/csv
Content-Disposition: attachment; filename="report_bt_7f3a.csv"
```

**Not complete yet — `409`:**

```json
{
  "success": false,
  "data": null,
  "error": { "code": "BACKTEST_NOT_COMPLETE", "message": "Backtest is still running; report unavailable.", "details": [] },
  "meta": { "request_id": "req_01JABD201", "timestamp": "2026-07-07T10:33:00Z" }
}
```

---

## Appendices

### Appendix A — Library choices (2025/2026 current)

| Concern | Recommended | Notes |
|---|---|---|
| JWT encode/decode | **PyJWT** (`import jwt`) | FastAPI's official tutorial now uses PyJWT (python-jose is no longer the doc default). |
| Password hashing | **pwdlib** with **Argon2id** (`PasswordHash.recommended()`) | FastAPI docs' current default. `passlib[bcrypt]` remains a valid, common alternative. |
| Validation | **Pydantic v2** | `ConfigDict(from_attributes=True)` replaces v1 `class Config: orm_mode = True`. |
| ORM | **SQLAlchemy 2.x** (async engine for prod) | `async_sessionmaker` + `AsyncSession`; SQLite for dev, PostgreSQL for prod. |
| Task queue | Celery / ARQ / RQ, or FastAPI `BackgroundTasks` for the simplest dev setup | Needed for async backtests (§6). |
| Rate limiting | slowapi (+ Redis in prod) | Emits `Retry-After` and `X-RateLimit-*`. |

### Appendix B — Auth dependency cheat-sheet

| Dependency | Guarantees | Use on |
|---|---|---|
| `get_current_user` | Valid access token, active user | Any authed route |
| `get_current_active_verified_user` | + email verified | Most business routes |
| `require_admin` | + role == `admin` | Admin panel routes |
| ownership check in service layer | resource `owner_id == user.id` | Strategies/backtests/reports mutations |

### Appendix C — Sources

- [FastAPI — OAuth2 with Password (and hashing), Bearer with JWT tokens](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/)
- [FastAPI — OAuth2 scopes (roles/permissions)](https://fastapi.tiangolo.com/advanced/security/oauth2-scopes/)
- [Pydantic — Configuration (`ConfigDict`, `from_attributes`)](https://docs.pydantic.dev/latest/api/config/)
- [Pydantic — Models](https://docs.pydantic.dev/latest/concepts/models/)
- [Securing FastAPI Endpoints with OAuth2 and JWT in 2025 (Medium)](https://medium.com/@bhagyarana80/securing-fastapi-endpoints-with-oauth2-and-jwt-in-2025-2c31bb14cb58)
- [JWT in FastAPI, the Secure Way — Refresh Tokens Explained (Medium)](https://medium.com/@jagan_reddy/jwt-in-fastapi-the-secure-way-refresh-tokens-explained-f7d2d17b1d17)
- [FastAPI Authentication Guide: JWT, Refresh Tokens & Security (KowashLab)](https://kowashlab.com/blog/fastapi-authentication-guide)

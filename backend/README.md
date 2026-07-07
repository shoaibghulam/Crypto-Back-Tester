# Crypto Backtesting Platform — Backend

FastAPI backend for testing trading strategies against historical crypto OHLCV
data. Clean layered architecture; see [`../docs`](../docs) for the full design.

## Stack
FastAPI · Pydantic v2 · SQLAlchemy 2.0 (async) · Alembic · SQLite (dev) →
PostgreSQL (prod) · dual-token JWT (PyJWT + Argon2) · pandas/numpy backtesting
engine · ccxt market-data ingestion.

## Layout
```
app/
  api/            # routers (thin) + deps  — api/v1/endpoints/*
  core/           # config, security, exceptions
  database/       # Base, async engine/session
  models/         # SQLAlchemy 2.0 models (9 tables)
  schemas/        # Pydantic v2 (Create/Update/Read + DSL)
  services/       # business logic; transaction boundaries
    engine/       # framework-free backtesting core (pure functions)
migrations/       # Alembic (async, portable SQLite↔Postgres)
tests/
```
Dependency rule: `api → services → models`; `core`/`database` are leaves. The
`services/engine/` package imports nothing from `app.` — it's pure numpy/pandas.

## Quickstart (dev)
```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows;  source .venv/bin/activate on Unix
pip install -r requirements.txt

cp .env.example .env          # then set JWT_SECRET_KEY
python -m scripts.seed        # seed indicator catalog (after migrate/create)

uvicorn app.main:app --reload # docs at http://localhost:8000/docs
```
In dev (SQLite) the app creates tables on startup. For prod use Alembic:
```bash
alembic revision --autogenerate -m "init"
alembic upgrade head
```

## API (v1, prefix `/api/v1`)
`/auth` (register, login, refresh, me) · `/users` · `/strategies` (CRUD) ·
`/backtests` (create=202 + poll `/status`, then `/results`) · `/reports`
(+ `/export`) · `/assets` (+ candles, timeframes) · `/indicators` (catalog).

Every response uses the envelope `{success, data, error, meta}`.

## Backtest lifecycle
`POST /backtests` → `202` QUEUED → background task runs the engine in a
threadpool (CPU-bound, off the event loop) → poll `GET /backtests/{id}/status`
→ `GET /backtests/{id}/results` when `completed`. See docs/02 and docs/04.

## Tests
```bash
pytest                    # all
pytest tests/engine       # engine unit tests (indicators, DSL, metrics)
```

## Notes / follow-ups
- Email verification and refresh-token rotation are stubbed for the MVP
  (documented in docs/02); resource routes require an active user, not yet a
  verified one.
- Production job execution should move from `BackgroundTasks` to Celery
  process workers (docs/01 async boundary).
- PDF export via reportlab is a follow-up; CSV/JSON export works.

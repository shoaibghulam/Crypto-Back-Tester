# Crypto Backtesting Platform

Web platform for testing crypto trading strategies against historical market data — no real money at risk. Build a strategy from technical indicators, run it over real OHLCV data, and see how it would have performed with realistic fees and slippage.

> **Status:** MVP. Backend + engine (39 tests passing) and full Next.js frontend both run locally end to end.

## Stack

| Layer | Tech |
|-------|------|
| Frontend | Next.js 15 (App Router) · TypeScript · Tailwind v4 · TanStack Query v5 · TradingView lightweight-charts v5 |
| Backend | FastAPI · Pydantic v2 · SQLAlchemy 2.0 (async) · Alembic |
| Engine | Custom vectorized backtester (numpy/pandas) · pandas-ta indicators |
| Data | ccxt (Binance/Bybit/OKX) · SQLite (dev) → PostgreSQL (prod) |
| Auth | Dual-token JWT (PyJWT + Argon2) |
| Deploy | Docker + Uvicorn + Nginx (frontend on Vercel-compatible standalone build) |

## Features

- **Visual strategy builder** — compose entry/exit rules from a JSON condition-tree DSL (no code).
- **8 indicators** — SMA, EMA, RSI, MACD, Bollinger Bands, ATR, VWAP, Stochastic RSI.
- **Realistic backtests** — maker/taker fees, slippage, stop-loss/take-profit, position sizing.
- **Institutional metrics** — total return, net profit, win rate, Sharpe, profit factor, max drawdown, avg trade.
- **Interactive charts** — candlesticks with buy/sell markers, equity curve, drawdown.
- **Async job pipeline** — backtests run off-request (202 + poll) so the API stays responsive.
- **Export** — CSV / JSON.

## Repository layout

```
backend/    FastAPI app — api/ services/ (incl. framework-free engine/) models/ schemas/ + Alembic + tests
frontend/   Next.js app — app/ components/ hooks/ services/ types/ lib/
docs/       Architecture & design reference (00-overview → 05-data-and-database)
nginx/      Reverse-proxy config for the Docker deployment
docker-compose.yml   Production-style stack (Postgres + backend + frontend + Nginx)
DEPLOYMENT.md        How to run locally and with Docker
```

## Quickstart (local, no Docker)

**Backend** (`:8000`):
```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # (Unix: source .venv/bin/activate)
pip install -r requirements.txt
pip install --no-deps pandas-ta==0.4.71b0            # see requirements.txt note
cp .env.example .env                                 # set a real JWT_SECRET_KEY
python -m scripts.seed                               # indicators + sample assets
python -m scripts.ingest BTC/USDT 1h 2024-01-01 2024-04-01 binance   # real OHLCV
uvicorn app.main:app --reload                        # http://localhost:8000/docs
```

**Frontend** (`:3000`):
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev                                          # http://localhost:3000
```

Full instructions (including Docker) in [DEPLOYMENT.md](DEPLOYMENT.md). Design decisions in [docs/00-overview.md](docs/00-overview.md).

## Testing

```bash
cd backend && pytest        # 39 tests: engine, API smoke, full backtest flow
cd frontend && npm run build
```

## License

Not yet specified.

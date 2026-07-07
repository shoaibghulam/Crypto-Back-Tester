# Crypto Backtesting Platform — Frontend

Next.js 15 (App Router) + TypeScript + Tailwind v4 client for the backtesting
platform. Full design in [`../docs/03-frontend-screens.md`](../docs/03-frontend-screens.md).

## Stack
Next.js App Router · TanStack Query v5 · Axios (JWT refresh-on-401) · React Hook
Form + Zod · **TradingView lightweight-charts v5** (candles, equity, drawdown) ·
Recharts (categorical bars) · dark-luxury trading theme via Tailwind v4 tokens.

## Structure (`src/`)
```
app/           route groups: (marketing) public · (auth) · (app) authenticated shell · /admin role-gated
components/    ui/ layout/ charts/ strategy/ reports/ trades/
hooks/         TanStack Query hooks (useAuth, useStrategies, useBacktest, useReferenceData)
services/      apiClient (+ tokenStore, refresh) · one service per API group · queryKeys
types/         mirror backend Pydantic schemas (envelope, DSL, backtest, …)
lib/           queryClient, providers, format
config/        env, nav
utils/         chart tokens, cn
middleware.ts  cheap cookie redirect (UX only; backend is the real boundary)
```

## Quickstart
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev            # http://localhost:3000  (proxies /api → http://localhost:8000)
```
Run the backend too (`cd ../backend && uvicorn app.main:app`). `next.config.ts`
rewrites `/api/*` to the FastAPI origin so the browser stays same-origin in dev.

## Scripts
- `npm run dev` · `npm run build` · `npm run start`
- `npm run typecheck` — `tsc --noEmit`
- `npm run lint`

## Screens
Landing · Login/Register · Dashboard · Strategies (list + visual builder) ·
Backtests (config + live-polling run + charts) · Reports · Charts (market
explorer) · Settings · Billing · Admin. Backtest status polls every 2s until
terminal, then loads results (metrics grid, candlesticks + trade markers,
equity curve, drawdown, trade history, CSV/JSON export).

## Auth & tokens
Access token in memory; refresh token in localStorage + a non-sensitive `rt`
presence cookie for middleware. On 401 a single shared refresh re-mints tokens.
Production hardening (httpOnly refresh cookie) is noted in docs/03 §6.

## Notes
- Charts are `dynamic(..., { ssr: false })` (canvas, client-only).
- Candle charts need ingested OHLCV in the backend (`ccxt` backfill) to render.
- Verify types with `npm run typecheck`.

# Frontend Architecture & Screen Design Reference
### Crypto Backtesting Platform — Next.js App Router

> **Scope.** This document is the single source of truth for the frontend: route
> structure, folder tree, per-screen design specs, charting strategy, the data
> layer (Axios + TanStack Query + React Hook Form), client-side auth, and the
> design system. It maps directly to the Technical Specification
> (`Crypto_Backtesting_Platform_Technical_Specification.txt`) and the FastAPI API
> surface (`/api/auth`, `/api/users`, `/api/strategies`, `/api/backtests`,
> `/api/reports`, `/api/assets`, `/api/indicators`).

**Stack (confirmed current for 2025/2026):**

| Concern | Choice | Notes |
|---|---|---|
| Framework | Next.js 15 (App Router, RSC) | Server Components by default; Client Components only where interactive. |
| Language | TypeScript (strict) | Shared types mirror backend Pydantic schemas. |
| Styling | Tailwind CSS v4 + CSS custom-property tokens | Dark-luxury trading theme (argued in §7). |
| Forms | React Hook Form + Zod resolver | Schema validation at the boundary. |
| HTTP | Axios instance w/ JWT interceptors | Access token + refresh-on-401. |
| Server state | TanStack Query v5 | Caching, polling backtest status, invalidation. |
| Candlesticks | **TradingView lightweight-charts v5** | Industry standard; see §4. |
| Line/bar/area charts | lightweight-charts (equity, drawdown) + Recharts (report bars/pies) | See §4. |

---

## 1. Next.js App Router Route Structure

### 1.1 Principle: route groups split public vs authenticated shells

Two **route groups** (folders in parentheses — they organize layouts without
appearing in the URL) give us two independent layout trees:

- `(marketing)` — public, SEO-rendered, no app chrome.
- `(app)` — authenticated, wrapped in the persistent Sidebar + Navigation shell.

Auth pages live in their own `(auth)` group so they get a centered, chrome-less
layout distinct from both.

```
src/app/
├── layout.tsx                 # Root: <html>, fonts, ThemeProvider, Providers (QueryClient)
├── globals.css                # Tailwind + design tokens
├── not-found.tsx
├── error.tsx                  # Root error boundary (client)
│
├── (marketing)/               # PUBLIC — SEO, static/ISR
│   ├── layout.tsx             # Marketing nav + footer (server component)
│   └── page.tsx               # Landing page  →  "/"
│
├── (auth)/                    # PUBLIC — centered card shell, redirect if already authed
│   ├── layout.tsx
│   ├── login/page.tsx         # "/login"
│   ├── register/page.tsx      # "/register"
│   └── verify-email/page.tsx  # "/verify-email"  (email verification landing)
│
└── (app)/                     # AUTHENTICATED — Sidebar + Navigation shell
    ├── layout.tsx             # Guards session, renders <AppShell> (Sidebar + Topbar)
    ├── dashboard/page.tsx             # "/dashboard"
    ├── strategies/
    │   ├── page.tsx                   # "/strategies"        (list)
    │   ├── new/page.tsx               # "/strategies/new"    (Strategy Builder)
    │   └── [strategyId]/
    │       ├── page.tsx               # "/strategies/:id"    (view/edit builder)
    │       └── edit/page.tsx
    ├── backtests/
    │   ├── page.tsx                   # "/backtests"         (runs list)
    │   ├── new/page.tsx               # "/backtests/new"     (config + run)
    │   └── [backtestId]/
    │       ├── page.tsx               # "/backtests/:id"     (run status/summary)
    │       ├── charts/page.tsx        # "/backtests/:id/charts"
    │       └── report/page.tsx        # "/backtests/:id/report"  (Reports)
    ├── charts/page.tsx                # "/charts"  (standalone market explorer)
    ├── reports/page.tsx               # "/reports" (report library across runs)
    ├── settings/page.tsx              # "/settings"
    ├── billing/page.tsx               # "/billing"
    └── admin/
        ├── layout.tsx                 # extra role guard (admin only)
        ├── page.tsx                   # "/admin"
        ├── users/page.tsx
        └── assets/page.tsx
```

### 1.2 Public vs authenticated matrix

| Route | Group | Access | Rendering |
|---|---|---|---|
| `/` | marketing | Public | Static / ISR (SEO) |
| `/login`, `/register`, `/verify-email` | auth | Public (redirect authed → `/dashboard`) | Client islands in server shell |
| `/dashboard` | app | Auth | Server shell + client data islands |
| `/strategies/**` | app | Auth | Mixed |
| `/backtests/**` | app | Auth | Mixed (heavy client charts) |
| `/charts` | app | Auth | Client (chart-heavy) |
| `/reports` | app | Auth | Mixed |
| `/settings`, `/billing` | app | Auth | Mixed |
| `/admin/**` | app | Auth **+ admin role** | Server-guarded |

### 1.3 Middleware auth guard (`src/middleware.ts`)

Middleware is the **first line of defense / UX convenience** — it does a cheap
presence + shape check on the token cookie and redirects, but it is **not** the
security boundary. The backend re-verifies every request, and protected data
fetches re-check auth server-side.

```ts
// src/middleware.ts  (runs on Edge runtime — keep it lightweight)
import { NextResponse, type NextRequest } from 'next/server';

const AUTH_PAGES = ['/login', '/register'];
const PROTECTED_PREFIXES = ['/dashboard', '/strategies', '/backtests', '/charts',
  '/reports', '/settings', '/billing', '/admin'];

export function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;
  // Refresh token stored as httpOnly cookie (see §6); presence = "maybe authed".
  const hasSession = Boolean(req.cookies.get('rt')?.value);

  const isProtected = PROTECTED_PREFIXES.some(p => pathname.startsWith(p));
  if (isProtected && !hasSession) {
    const url = req.nextUrl.clone();
    url.pathname = '/login';
    url.searchParams.set('next', pathname);   // return-to after login
    return NextResponse.redirect(url);
  }
  if (AUTH_PAGES.includes(pathname) && hasSession) {
    return NextResponse.redirect(new URL('/dashboard', req.url));
  }
  return NextResponse.next();
}

export const config = {
  matcher: ['/((?!_next/static|_next/image|favicon.ico|assets).*)'],
};
```

> **Security note (current best practice):** never rely on middleware alone.
> The `(app)/layout.tsx` server component and the FastAPI endpoints independently
> verify the session/JWT. Admin routes add a role check in `(app)/admin/layout.tsx`.

### 1.4 Server vs Client component guidance

**Default to Server Components.** Reach for `'use client'` only when a subtree
needs interactivity, browser APIs, or a stateful hook.

| Must be **Client** | Stays **Server** |
|---|---|
| All chart components (canvas/DOM, `useEffect`) | Page shells, layouts, static content |
| Strategy Builder (drag/interactive form state) | Marketing/landing sections |
| Any component using RHF, TanStack Query hooks, `useState`/`useEffect` | Metadata, `generateMetadata`, SEO |
| Sidebar/Navigation (active-route, toggles) | Route-group layout wrappers |
| Live-polling backtest status | — |

**Where data fetching happens.** This app is a **client-driven SPA over a
separate FastAPI origin** using bearer JWTs, so the primary data layer is
**TanStack Query in client components** (tokens live in memory; see §6). Server
Components are used for the shell, SEO metadata, and role gating — not for
authenticated API calls (a browser bearer token is not available on the server).
Where we want server-fetched authed data later, we would forward the httpOnly
cookie via a route handler; for v1 keep authed reads client-side. Public landing
content is fully server-rendered.

---

## 2. `src/` Folder Tree

Matches the spec (`components/ app/ hooks/ services/ types/ utils/`), organized
**by feature/domain**, many small files over few large ones.

```
src/
├── app/                              # (routes — see §1)
│
├── components/
│   ├── layout/
│   │   ├── AppShell.tsx              # Sidebar + Topbar composition (client)
│   │   ├── Sidebar.tsx               # collapsible nav, active-route aware
│   │   ├── Navigation.tsx            # top bar: asset switcher, user menu, plan badge
│   │   ├── MarketingNav.tsx
│   │   └── Footer.tsx
│   ├── ui/                           # design-system primitives (headless + styled)
│   │   ├── Button.tsx  Input.tsx  Select.tsx  Switch.tsx  Slider.tsx
│   │   ├── Card.tsx  SurfaceCard.tsx  Badge.tsx  Tag.tsx
│   │   ├── Dialog.tsx  Drawer.tsx  Tabs.tsx  Tooltip.tsx  Popover.tsx
│   │   ├── Table.tsx  Pagination.tsx  Skeleton.tsx  Spinner.tsx
│   │   ├── Toast.tsx  EmptyState.tsx  ErrorState.tsx  StatTile.tsx
│   │   └── Progress.tsx
│   ├── charts/
│   │   ├── CandlestickChart.tsx      # lightweight-charts wrapper (dynamic import)
│   │   ├── ChartContainer.tsx        # sizing/resize-observer + theme wiring
│   │   ├── EquityCurveChart.tsx      # lightweight-charts area/line
│   │   ├── DrawdownChart.tsx         # lightweight-charts baseline/area (negative)
│   │   ├── TradeMarkersLayer.ts      # buy/sell markers via createSeriesMarkers
│   │   ├── IndicatorOverlay.ts       # SMA/EMA/BB lines on price pane
│   │   ├── IndicatorPane.tsx         # RSI/MACD/StochRSI sub-panes
│   │   └── PerformanceBarChart.tsx   # Recharts (monthly returns, win/loss)
│   ├── strategy/
│   │   ├── StrategyForm.tsx          # name/asset/timeframe meta
│   │   ├── RuleBuilder.tsx           # entry/exit visual rule groups
│   │   ├── RuleRow.tsx               # [indicator][operator][value/indicator]
│   │   ├── ConditionGroup.tsx        # AND/OR grouping
│   │   ├── IndicatorPanel.tsx        # add/configure indicators (params)
│   │   ├── IndicatorConfigCard.tsx   # per-indicator param form
│   │   └── RiskSettings.tsx          # SL/TP, position size, fees, slippage
│   ├── backtest/
│   │   ├── BacktestConfigForm.tsx    # asset, range, capital, fees, slippage
│   │   ├── RunProgress.tsx           # polling progress bar + phase labels
│   │   ├── BacktestStatusBadge.tsx
│   │   └── BacktestList.tsx
│   ├── reports/
│   │   ├── MetricsGrid.tsx           # StatTile grid of KPIs
│   │   ├── MetricCard.tsx
│   │   ├── ExportMenu.tsx            # PDF / CSV / JSON
│   │   └── ReportSummary.tsx
│   ├── trades/
│   │   ├── TradeHistoryTable.tsx     # ResultsTable specialization
│   │   └── TradeRow.tsx
│   ├── portfolio/
│   │   ├── PortfolioCards.tsx        # equity, P/L, open positions, win rate
│   │   └── PortfolioCard.tsx
│   ├── results/
│   │   └── ResultsTable.tsx          # generic sortable/paginated table
│   ├── billing/
│   │   ├── PlanCard.tsx  UsageMeter.tsx  InvoiceTable.tsx
│   └── admin/
│       ├── UserTable.tsx  AssetTable.tsx  AdminStatCards.tsx
│
├── hooks/
│   ├── useAuth.ts                    # session, login/logout, current user
│   ├── useStrategies.ts              # list/get/create/update/delete (TanStack)
│   ├── useBacktest.ts                # create + poll status
│   ├── useBacktestStatus.ts          # polling query (refetchInterval)
│   ├── useReport.ts                  # metrics + export
│   ├── useAssets.ts   useIndicators.ts
│   ├── useCandles.ts                 # OHLCV for a symbol/timeframe/range
│   ├── useDebouncedValue.ts
│   ├── useReducedMotion.ts
│   └── useUrlState.ts                # sync filters/tabs to search params
│
├── services/                         # API layer (no React here)
│   ├── apiClient.ts                  # Axios instance + interceptors (§5)
│   ├── auth.service.ts               # /api/auth
│   ├── users.service.ts              # /api/users
│   ├── strategies.service.ts         # /api/strategies
│   ├── backtests.service.ts          # /api/backtests
│   ├── reports.service.ts            # /api/reports
│   ├── assets.service.ts             # /api/assets
│   ├── indicators.service.ts         # /api/indicators
│   └── queryKeys.ts                  # centralized query-key factory
│
├── types/
│   ├── api.ts                        # ApiResponse<T> envelope, error shape
│   ├── auth.ts   user.ts
│   ├── strategy.ts                   # Rule, ConditionGroup, Indicator config
│   ├── indicator.ts                  # IndicatorType enum, param schemas
│   ├── backtest.ts                   # BacktestConfig, BacktestStatus, Trade
│   ├── report.ts                     # ReportMetrics
│   ├── candle.ts                     # OHLCV
│   └── chart.ts                      # marker/series view models
│
├── lib/                              # framework/config wiring
│   ├── queryClient.ts                # QueryClient factory + defaults
│   ├── providers.tsx                 # QueryClientProvider + Toaster + Theme
│   ├── zodSchemas/                   # RHF resolvers per form
│   └── format.ts                     # currency, %, dates, PnL coloring
│
├── utils/
│   ├── indicators.ts                 # client-side indicator math (preview only)
│   ├── colors.ts                     # PnL/status → token mapping
│   ├── csv.ts   downloadFile.ts      # client-side export helpers
│   └── tokens.ts                     # design-token constants for JS (charts)
│
├── styles/
│   ├── tokens.css   typography.css
│
├── config/
│   ├── nav.ts                        # sidebar route config
│   └── env.ts                        # typed env (NEXT_PUBLIC_API_URL, ...)
│
└── middleware.ts
```

---

## 3. Per-Screen Design Specs

Common conventions used below:
- **States** every data view implements: **loading** (skeletons, never layout
  shift), **empty** (illustrated `EmptyState` + primary CTA), **error**
  (`ErrorState` with retry that calls `query.refetch()`), **success**.
- **Envelope**: all endpoints return `ApiResponse<T>` = `{ success, data, error, meta? }`.

---

### 3.1 Landing Page — `/` (public)

- **Purpose:** convert visitors; explain backtesting value, showcase a live-ish
  candlestick + equity-curve visual, pricing teaser, CTA to register.
- **Rendering:** Server Component, static/ISR for SEO (`generateMetadata`).
- **Layout:** editorial hero (grid-breaking, asymmetric) → feature bento grid →
  "how it works" 3-step scrolly → indicator showcase → pricing preview → footer.
- **Components:** `MarketingNav`, hero with a **static/replayed** candlestick
  demo (no live data), `SurfaceCard` bento, `Button` CTAs, `Footer`.
- **Data:** none authenticated. Optional public `/api/assets` sample for the demo chart.
- **Actions:** Get started → `/register`; Sign in → `/login`; pricing → `/billing` (post-auth).
- **States:** essentially static; demo chart has a lightweight skeleton.

---

### 3.2 Login / Register — `/login`, `/register`, `/verify-email` (public)

- **Purpose:** authenticate; create account; verify email.
- **Layout:** split screen — left brand panel (dark, ambient gradient + muted
  candlestick motif), right centered auth card.
- **Components:** `StrategyForm`-independent auth forms built with **RHF + Zod**
  (`Input`, password strength meter, `Button` with pending state), inline field
  errors, top-level error banner.
- **Data / endpoints:**
  - Register → `POST /api/auth/register` → triggers backend email verification.
  - Login → `POST /api/auth/login` → `{ accessToken }` in body + refresh cookie set.
  - Verify → `GET /api/auth/verify-email?token=…`.
- **Actions:** submit; toggle show/hide password; "forgot password"; resend verify.
- **States:** field-level validation (blur + submit), submitting (disabled + spinner),
  server errors (invalid creds, unverified email → resend CTA), success → redirect
  to `?next` or `/dashboard`.

---

### 3.3 Dashboard — `/dashboard` (auth)

- **Purpose:** at-a-glance overview: portfolio KPIs, recent backtests, best/worst
  strategies, quick actions.
- **Layout:** `AppShell` (Sidebar + Topbar) → KPI **Portfolio Cards** row →
  two-column: recent backtests table (left, wider) + mini equity sparkline &
  activity (right).
- **Components:** `PortfolioCards`, `BacktestList` (recent 5), `EquityCurveChart`
  (compact), `PerformanceBarChart` (last-N returns), quick-action buttons
  ("New Strategy", "Run Backtest").
- **Data / endpoints:** `GET /api/users/me` (plan/usage), `GET /api/backtests?limit=5&sort=-created`,
  `GET /api/strategies?limit=5`, aggregate metrics from `/api/reports/summary`.
- **Actions:** open a backtest/report; create strategy; run backtest.
- **States:** skeleton KPI tiles + table rows; empty (new user → "Create your
  first strategy" onboarding card); error per-card (isolated boundaries so one
  failed query doesn't blank the page).

---

### 3.4 Strategy Builder — `/strategies/new`, `/strategies/:id/edit` (auth) — **DEPTH**

The centerpiece. A **visual entry/exit rule builder** plus **indicator
configuration**, all client-side with RHF `useFieldArray`.

**Purpose.** Let a trader compose a strategy without code: pick asset + timeframe,
add & configure indicators, then build **entry** and **exit** rule groups from
those indicators, price, and constants — with AND/OR logic — plus risk settings.

**Layout (3-pane, resizable):**

```
┌───────────────────────────────────────────────────────────────────────┐
│ Topbar: [Strategy name] [asset ▾] [timeframe ▾]   [Save] [Save & Backtest]│
├───────────────┬───────────────────────────────────┬─────────────────────┤
│ IndicatorPanel│  RuleBuilder                       │  Live Preview       │
│ (left rail)   │  ┌ Entry Rules (ConditionGroup) ─┐ │  CandlestickChart   │
│  + Add ind.   │  │ RuleRow: RSI(14) < 30   [AND] │ │  with configured    │
│  SMA  EMA     │  │ RuleRow: close > EMA(50)      │ │  indicator overlays │
│  RSI  MACD    │  └───────────────────────────────┘ │  (client-computed   │
│  BBANDS ATR   │  ┌ Exit Rules ───────────────────┐ │   preview values)   │
│  VWAP StochRSI│  │ RuleRow: RSI(14) > 70         │ │                     │
│  [configured  │  └───────────────────────────────┘ │  IndicatorPane(RSI) │
│   list w/     │  RiskSettings: SL% TP% size fees   │                     │
│   params]     │  slippage                          │                     │
└───────────────┴───────────────────────────────────┴─────────────────────┘
```

**Key components:**
- `IndicatorPanel` — palette of the 8 supported indicators (SMA, EMA, RSI, MACD,
  Bollinger Bands, ATR, VWAP, Stochastic RSI). Clicking adds an
  `IndicatorConfigCard` with type-specific params (e.g. RSI `period`; MACD
  `fast/slow/signal`; BBANDS `period/stdDev`). Each configured indicator becomes
  a **referenceable operand** in rule rows.
- `RuleBuilder` → `ConditionGroup` (AND/OR toggle, nestable) → `RuleRow`:
  `[left operand] [operator] [right operand]` where an operand is
  `indicator | price field (open/high/low/close/volume) | constant | crosses`.
  Operators: `> < >= <= == crossesAbove crossesBelow`.
- `RiskSettings` — stop-loss %, take-profit %, position sizing, fee %, slippage %.
- `Live Preview` — `CandlestickChart` with the configured overlays computed
  **client-side** (`utils/indicators.ts`) for instant feedback; this is preview
  only, the authoritative calc is the backend engine.

**Form model (RHF):** single form; `rules.entry[]` / `rules.exit[]` via
`useFieldArray`; Zod schema validates operand/operator compatibility. Immutable
updates only.

**Data / endpoints:**
- `GET /api/indicators` — indicator catalog + param metadata (drives the panel).
- `GET /api/assets` — symbols; `GET /api/assets/:symbol/candles?tf=` — preview data.
- `POST /api/strategies` / `PUT /api/strategies/:id` — persist.
- `GET /api/strategies/:id` — hydrate on edit.

**Actions:** add/remove/configure indicator; add/remove/reorder rule; toggle
AND/OR; group/ungroup; save; "Save & Backtest" (persists then routes to
`/backtests/new?strategyId=…`).

**States:** loading catalog/candles (skeleton rails + chart); empty (no rules →
inline hint "Add an entry condition"); invalid (disable Save, show per-row
errors, e.g. operand type mismatch); saving (button spinner); save error (toast +
keep form). Unsaved-changes guard on navigation.

---

### 3.5 Backtesting — `/backtests/new`, `/backtests/:id` (auth) — **DEPTH**

**Purpose.** Configure a run against a saved strategy, launch it, and track
progress to completion, then hand off to Charts/Report.

**Config form (`/backtests/new`):**
- **Layout:** two-column — left `BacktestConfigForm`, right summary/estimate card.
- **Fields (RHF + Zod):** strategy (prefilled if `?strategyId`), asset symbol,
  timeframe (1m/5m/15m/1h/4h/1d), date range (start/end), initial capital,
  fee %, slippage %, optional leverage. Validate range ≤ data availability
  (from `/api/assets/:symbol`).
- **Endpoints:** `GET /api/strategies`, `GET /api/assets`,
  `POST /api/backtests` → `{ backtestId, status: 'queued' }`.

**Run + progress (`/backtests/:id`):**
Backtesting is async on the backend (load candles → indicators → entry → exit →
fees/slippage → stats → save). The UI **polls status** with TanStack Query.

- **Component:** `RunProgress` — phase stepper ("Loading candles → Computing
  indicators → Simulating trades → Generating stats") + progress bar +
  `BacktestStatusBadge` (`queued|running|completed|failed`).
- **Polling (see §5.4):** `useBacktestStatus(id)` with a **functional
  `refetchInterval`** that returns `2000`ms while `running`/`queued` and `false`
  once `completed`/`failed`. On `completed`, invalidate report/charts queries and
  reveal "View Charts" + "View Report" CTAs.
- **Endpoints:** `GET /api/backtests/:id` (status + progress),
  `GET /api/backtests/:id/trades` (on completion).

**Actions:** run; cancel (if backend supports `POST /api/backtests/:id/cancel`);
re-run; navigate to charts/report.

**States:** submitting config; queued (indeterminate); running (progress %,
phase labels, poll); completed (success banner + CTAs); failed (error reason +
retry); if user leaves and returns, polling resumes from current status.

---

### 3.6 Charts — `/backtests/:id/charts` and standalone `/charts` (auth) — **DEPTH**

**Purpose.** Visualize price action with the strategy's trades and results:
candlesticks, **buy/sell markers**, **equity curve**, **drawdown**, and
**indicator overlays**. `/charts` is a standalone market explorer (no run
context); `/backtests/:id/charts` overlays that run's trades/equity.

**Layout (stacked synchronized panes):**

```
┌──────────────────────────────────────────────────────────┐
│ Toolbar: [symbol ▾][timeframe ▾][indicators ▾][range]     │
├──────────────────────────────────────────────────────────┤
│  Pane 0  Candlesticks + SMA/EMA/BB overlays + ▲▼ markers  │  ← main price pane
│          + volume histogram (overlay, bottom 30%)          │
├──────────────────────────────────────────────────────────┤
│  Pane 1  RSI(14)          (IndicatorPane)                  │  ← sub-pane
├──────────────────────────────────────────────────────────┤
│  Pane 2  MACD             (IndicatorPane)                  │  ← sub-pane
├──────────────────────────────────────────────────────────┤
│  Equity curve  (EquityCurveChart)                          │
├──────────────────────────────────────────────────────────┤
│  Drawdown      (DrawdownChart, baseline, negative fill)    │
└──────────────────────────────────────────────────────────┘
```

**Components & lightweight-charts v5 wiring:**
- `CandlestickChart` — `chart.addSeries(CandlestickSeries, …)`; volume via
  `addSeries(HistogramSeries, { priceScaleId: '' })` overlay in bottom 30%.
- `TradeMarkersLayer` — buy/sell markers with the v5 **primitive**
  `createSeriesMarkers(series, [...])` (v4's `series.setMarkers` was removed):
  buys = `aboveBar`/`arrowUp` (long-accent green), sells = `belowBar`/`arrowDown`
  (red). Marker time only; vertical position auto from candle high/low.
- `IndicatorOverlay` — SMA/EMA/BB drawn as line series on **pane 0**.
- `IndicatorPane` — oscillators (RSI, MACD, Stochastic RSI, ATR) on their own
  **panes** via the v5 `paneIndex` argument / `series.moveToPane(n)`; all panes
  share one time scale (crosshair syncs automatically within a single chart).
- `EquityCurveChart` — area/line series of portfolio value over time.
- `DrawdownChart` — baseline series filled negative to emphasize drawdown depth.

**Data / endpoints:**
- `GET /api/assets/:symbol/candles?tf=&from=&to=` → OHLCV (`useCandles`).
- `GET /api/backtests/:id/trades` → markers.
- `GET /api/reports/:backtestId` → equity curve + drawdown series.
- `GET /api/indicators/compute` (or client `utils/indicators.ts` for overlays).

**Actions:** change symbol/timeframe (URL state); toggle indicators on/off; zoom/
pan (native); hover crosshair tooltip (OHLCV + trade info); jump to next/prev trade.

**States:** loading (chart skeleton, keep container height to avoid CLS); empty
(no candles for range); error (retry); reduced-motion respected (disable
animated fit). **Heavy libs are `dynamic()`-imported, client-only** (see §4.3).

---

### 3.7 Reports — `/backtests/:id/report`, `/reports` (auth) — **DEPTH**

**Purpose.** Present performance metrics for a completed run and export them.
`/reports` is the library of all past reports; `/backtests/:id/report` is one run.

**Layout:** header (strategy • asset • timeframe • date range • `ExportMenu`) →
**MetricsGrid** of KPI `StatTile`s → equity + drawdown mini-charts → win/loss &
monthly-returns bar charts → **TradeHistoryTable**.

**Metrics (`MetricsGrid`, per spec):** Total Return, Net Profit, Win Rate,
Loss Rate, Sharpe Ratio, Profit Factor, Maximum Drawdown, Average Trade,
Number of Trades. Each `MetricCard` shows value, delta/context, and semantic
color (positive green / negative red / neutral).

**Components:** `MetricsGrid` + `MetricCard`, `EquityCurveChart`, `DrawdownChart`,
`PerformanceBarChart` (Recharts — monthly returns, win/loss distribution),
`TradeHistoryTable` (sortable, paginated, filter by side/outcome), `ExportMenu`.

**Data / endpoints:** `GET /api/reports/:backtestId` (metrics + series),
`GET /api/backtests/:id/trades` (table), `GET /api/reports` (library list),
export: `GET /api/reports/:id/export?format=pdf|csv|json`.

**Export actions:** **PDF** (server-rendered via backend for fidelity), **CSV**
and **JSON** (backend endpoint; CSV also client-generatable from loaded trades
via `utils/csv.ts` + `downloadFile.ts` as a fallback). `ExportMenu` handles the
download + pending/toast states.

**States:** loading (KPI + chart skeletons); empty (run has no trades →
"No trades were generated"); error; export in-progress (menu item spinner) and
export failure toast.

---

### 3.8 Settings — `/settings` (auth)

- **Purpose:** profile, password, email verification status, API/data prefs,
  theme, notifications, danger zone (delete account).
- **Layout:** left section nav (`Tabs` as URL state) + right form panels.
- **Components:** RHF forms (`Profile`, `Security`, `Preferences`), `Switch`,
  `Dialog` for destructive confirms.
- **Endpoints:** `GET/PUT /api/users/me`, `POST /api/auth/change-password`,
  `POST /api/auth/resend-verification`, `DELETE /api/users/me`.
- **Actions:** save profile; change password; toggle theme/notifications; delete.
- **States:** loading profile; saving (per-panel); success toast; validation +
  server errors; confirmation gating on destructive actions.

---

### 3.9 Billing — `/billing` (auth)

- **Purpose:** show current plan, usage vs limits (backtests/month, data range),
  upgrade/downgrade, invoices.
- **Layout:** current plan card + `UsageMeter`s → plan comparison `PlanCard`s →
  `InvoiceTable`.
- **Components:** `PlanCard`, `UsageMeter`, `InvoiceTable`, upgrade `Dialog`.
- **Endpoints:** `GET /api/users/me/subscription`, `GET /api/users/me/usage`,
  `GET /api/users/me/invoices`, `POST /api/billing/checkout` (or portal redirect).
- **Actions:** upgrade/downgrade; open billing portal; download invoice.
- **States:** loading; error; usage near-limit warning styling; pending checkout.

---

### 3.10 Admin Panel — `/admin/**` (auth + admin role)

- **Purpose:** operate the platform — manage users, assets/market data, and view
  platform stats.
- **Guard:** `(app)/admin/layout.tsx` re-checks `user.role === 'admin'` server-side
  (backend enforces on every admin endpoint too).
- **Layout:** admin sub-nav → stat cards → data tables.
- **Components:** `AdminStatCards`, `UserTable` (search, role toggle, disable),
  `AssetTable` (add/refresh symbols, trigger data ingest).
- **Endpoints (admin-scoped):** `GET /api/users` (paginated),
  `PATCH /api/users/:id`, `GET/POST /api/assets`, `POST /api/assets/:symbol/sync`,
  `GET /api/admin/stats`.
- **Actions:** search/filter users; change roles; enable/disable; add asset;
  trigger historical-data sync.
- **States:** loading tables; empty; error; per-row action pending; permission
  denied → redirect `/dashboard` with toast.

---

## 4. Charting Recommendation

### 4.1 Candlesticks → **TradingView lightweight-charts v5** (strong recommendation)

**Why it is the right call over Chart.js/Recharts for financial candlesticks:**

1. **Purpose-built for finance.** Native candlestick, OHLC, histogram (volume),
   baseline, and area series; crosshair, price/time scales, and pane support are
   first-class. Chart.js needs a third-party financial plugin; Recharts has no
   real candlestick primitive.
2. **Performance.** HTML5-canvas renderer built for large time series (tens of
   thousands of candles) with smooth zoom/pan — exactly the backtest workload.
   Recharts/Chart.js are SVG/DOM-heavier and degrade at that scale.
3. **Tiny footprint.** ~35kB in v5 (16% smaller than v4) with improved
   tree-shaking — good for our bundle budgets.
4. **Markers & multi-pane, which we need directly:**
   - Buy/sell markers via the v5 `createSeriesMarkers(series, [...])` primitive
     (marker takes `time` only; vertical position derives from the candle).
   - Indicator **overlays** (SMA/EMA/BBANDS) as line series on the price pane.
   - Oscillator **sub-panes** (RSI/MACD/StochRSI/ATR) via the v5 `paneIndex`
     argument / `moveToPane()`, all sharing one synchronized time scale.
   - Volume as a histogram overlay (`priceScaleId: ''`, bottom 30%).

**v5 API notes (breaking vs v4 — code must target v5):**
- Create series with the generic factory: `chart.addSeries(CandlestickSeries, opts)`,
  not the removed `addCandlestickSeries()`.
- Markers moved to a primitive: `import { createSeriesMarkers }` — `series.setMarkers`
  no longer exists.
- Multi-pane is native (`paneIndex` / `moveToPane`).

### 4.2 Equity / drawdown / performance charts

| Chart | Library | Rationale |
|---|---|---|
| **Equity curve** | lightweight-charts (Area/Line) | Time-aligned with price; can share tooling/theme; handles long series. |
| **Drawdown** | lightweight-charts (Baseline/Area, negative fill) | Time series; baseline series expresses "below zero" cleanly. |
| **Monthly returns / win-loss / distribution** | **Recharts** | Categorical bars/pies, easy labels/legends, React-friendly; not time-series-heavy. |
| **KPI sparklines** | lightweight-charts (tiny) or inline SVG | Lightweight, no axes. |

**Rule of thumb:** *time-series & anything aligned to candles → lightweight-charts;
categorical/aggregate report visuals → Recharts.* This keeps one canvas engine for
all synchronized market/equity views and a simple React library for report bars —
avoiding a heavyweight second time-series lib.

### 4.3 Dynamic import (mandatory for chart libs)

Charts are client-only and heavy, so they must not enter the server bundle or
block first paint:

```tsx
// components/charts/CandlestickChart.tsx is 'use client'
import dynamic from 'next/dynamic';

const CandlestickChart = dynamic(
  () => import('@/components/charts/CandlestickChart'),
  { ssr: false, loading: () => <ChartSkeleton height={480} /> }
);
```

Also import the library modules lazily where possible and always create/destroy
the chart inside `useEffect` with a `ResizeObserver` and cleanup
(`chart.remove()`), reading theme colors from `utils/tokens.ts`.

---

## 5. Data Layer

### 5.1 Axios client with JWT interceptors (`services/apiClient.ts`)

- **Access token** kept **in memory** (module variable, set by `useAuth`), attached
  as `Authorization: Bearer …` by a **request interceptor**.
- **Refresh token** stored as an **httpOnly, Secure, SameSite cookie** set by the
  backend (not readable by JS) — this is what middleware checks for presence.
- **Response interceptor** handles **401 → refresh once → retry**, with a shared
  in-flight refresh promise so concurrent 401s don't trigger multiple refreshes.

```ts
// services/apiClient.ts
import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios';
import { env } from '@/config/env';

let accessToken: string | null = null;
export const setAccessToken = (t: string | null) => { accessToken = t; };

export const api = axios.create({
  baseURL: env.NEXT_PUBLIC_API_URL,   // FastAPI origin
  withCredentials: true,               // send refresh cookie
  timeout: 20_000,
});

api.interceptors.request.use((cfg: InternalAxiosRequestConfig) => {
  if (accessToken) cfg.headers.Authorization = `Bearer ${accessToken}`;
  return cfg;
});

let refreshing: Promise<string> | null = null;

api.interceptors.response.use(
  (r) => r,
  async (error: AxiosError) => {
    const original = error.config as InternalAxiosRequestConfig & { _retry?: boolean };
    if (error.response?.status === 401 && !original._retry && !original.url?.includes('/auth/')) {
      original._retry = true;
      try {
        refreshing ??= api.post('/api/auth/refresh')          // uses httpOnly cookie
          .then((res) => { const t = res.data.data.accessToken; setAccessToken(t); return t; })
          .finally(() => { refreshing = null; });
        const token = await refreshing;
        original.headers.Authorization = `Bearer ${token}`;
        return api(original);
      } catch (e) {
        setAccessToken(null);
        if (typeof window !== 'undefined') window.location.href = '/login';
        return Promise.reject(e);
      }
    }
    return Promise.reject(error);
  }
);
```

### 5.2 TanStack Query — query keys & caching

- **Centralized key factory** (`services/queryKeys.ts`) for cache-safe invalidation:

```ts
export const qk = {
  me: ['me'] as const,
  strategies: (params?: object) => ['strategies', params ?? {}] as const,
  strategy: (id: string) => ['strategy', id] as const,
  assets: ['assets'] as const,
  candles: (sym: string, tf: string, range?: object) => ['candles', sym, tf, range ?? {}] as const,
  indicators: ['indicators'] as const,
  backtests: (params?: object) => ['backtests', params ?? {}] as const,
  backtest: (id: string) => ['backtest', id] as const,
  backtestStatus: (id: string) => ['backtest', id, 'status'] as const,
  trades: (id: string) => ['backtest', id, 'trades'] as const,
  report: (id: string) => ['report', id] as const,
};
```

- **Defaults (`lib/queryClient.ts`):** `staleTime` 30–60s for lists, longer for
  the (immutable) candle history; `retry: 1`; `refetchOnWindowFocus: false` for
  dashboards; a global error → toast.
- **Mutations** (create strategy/backtest, settings) invalidate the relevant keys
  on success; optimistic updates for cheap toggles only.

### 5.3 React Hook Form for all forms

- Auth, Strategy Builder (`useFieldArray` for rules), Backtest config, Settings.
- **Zod resolver** per form in `lib/zodSchemas/`; validate on blur + submit.
- Immutable updates; disable submit while `formState.isSubmitting`; map server
  422 field errors back into `setError`.

### 5.4 Polling backtest status (functional `refetchInterval`)

Current TanStack v5 pattern — pass a function to stop polling on terminal state
(`onSuccess`/`onError` callbacks were removed in v5, so drive side effects from
component `useEffect` reacting to `data.status`):

```ts
// hooks/useBacktestStatus.ts
export function useBacktestStatus(id: string) {
  return useQuery({
    queryKey: qk.backtestStatus(id),
    queryFn: () => backtests.getStatus(id),
    refetchInterval: (query) => {
      const s = query.state.data?.status;
      return s === 'completed' || s === 'failed' ? false : 2_000;
    },
    refetchIntervalInBackground: false,
  });
}
```

On terminal status, a `useEffect` invalidates `qk.report(id)` / `qk.trades(id)`
and flips the UI to the results CTAs.

### 5.5 URL-as-state for filters/tabs

Persist shareable/back-button-friendly state in the URL search params
(`useUrlState` over `useSearchParams` + `router.replace`):

- Charts: `symbol`, `tf`, `from`, `to`, active indicators.
- Tables (backtests/reports/trades): `page`, `sort`, `filter`, `side`.
- Settings/Admin: active `tab`.

Server state stays in TanStack Query; client-only UI state (open drawers) stays
local — no duplication of server data into a client store.

---

## 6. Client-Side Auth Handling

**Token storage strategy (chosen for XSS/CSRF balance):**
- **Access token → in memory only** (never `localStorage`) → not exfiltratable by
  persistent XSS, short-lived.
- **Refresh token → httpOnly + Secure + SameSite=Strict cookie**, set/rotated by
  the backend → not readable by JS; middleware only checks presence.

**Session bootstrap.** On app load, `Providers`/`useAuth` calls
`POST /api/auth/refresh` once; if it succeeds we get a fresh access token +
`GET /api/users/me`; if it fails, user is anonymous.

**Protected routes (defense in depth):**
1. `middleware.ts` — cheap cookie presence redirect (UX).
2. `(app)/layout.tsx` — verifies session and renders shell or redirects.
3. `(app)/admin/layout.tsx` — additional role gate.
4. **Backend** — authoritative check on every request.

**Refresh flow.** Interceptor catches 401 → single shared refresh call →
retry original request; on refresh failure clear in-memory token and redirect to
`/login?next=…`. Logout calls `POST /api/auth/logout` (clears cookie) and wipes
in-memory token + query cache (`queryClient.clear()`).

---

## 7. Design System Notes

### 7.1 Visual direction — **Dark-luxury trading dashboard** (argued)

This is the correct direction for a crypto backtesting tool, not a default:
- **Domain fit.** Traders live in dark terminals; candlesticks, equity curves,
  and P/L color-coding read best on deep neutral backgrounds with high-contrast
  accents. Dark reduces glare for long analysis sessions.
- **Data legibility.** A restrained dark palette lets semantic colors
  (green profit / red loss / amber warning) carry meaning without competing with
  UI chrome — color used semantically, not decoratively.
- **Perceived quality.** "Luxury" here = disciplined contrast, generous spacing
  rhythm, one refined accent, tactile surfaces (subtle elevation, hairline
  borders, faint grain) — deliberately **not** the flat gray-on-white template look.

> Landing page may run a **light-luxury** counterpart for marketing warmth; the
> app defaults to dark. Both themes are intentional (not auto dark-mode), toggled
> via `data-theme` on `:root`.

### 7.2 Tailwind design tokens (`styles/tokens.css`)

CSS custom properties (OKLCH) drive both Tailwind and the JS chart theme
(`utils/tokens.ts`), so charts and UI never drift:

```css
:root[data-theme='dark'] {
  --bg-base:      oklch(16% 0.02 260);   /* near-black navy */
  --bg-surface:   oklch(21% 0.02 260);
  --bg-elevated:  oklch(26% 0.02 260);
  --border-hair:  oklch(30% 0.02 260);
  --text-primary: oklch(96% 0.01 260);
  --text-muted:   oklch(72% 0.02 260);
  --accent:       oklch(78% 0.15 200);   /* refined cyan/teal */
  --pos:          oklch(75% 0.18 150);   /* profit green */
  --neg:          oklch(68% 0.20 25);    /* loss red */
  --warn:         oklch(80% 0.16 80);
  --radius: 12px;
  --space-section: clamp(3rem, 2rem + 4vw, 7rem);
  --ease-out-expo: cubic-bezier(0.16, 1, 0.3, 1);
}
```

- **Typography:** a character display/heading face (e.g. a grotesk) paired with a
  clean UI sans; **tabular/monospace numerals** for prices, P/L, and tables so
  digits align. Max two families.
- **Semantic color mapping** in `utils/colors.ts`: value ≥ 0 → `--pos`, < 0 →
  `--neg`, status → badge tokens. Never hardcode hex in components.
- **Depth:** hairline borders + low-spread shadows + surface elevation, not heavy
  drop-shadows; optional faint grain on hero/marketing.

### 7.3 Responsive breakpoints

`320 / 375 / 768 / 1024 / 1440 / 1920`. App shell: Sidebar collapses to icon rail
at `<1024`, drawer at `<768`. Charts use `ResizeObserver` (never fixed pixel
widths) and reserve height to avoid CLS. Tables become horizontally scrollable
cards on mobile. Strategy Builder 3-pane collapses to stacked tabs `<1024`.

### 7.4 Accessibility

- WCAG 2.2 AA contrast for text and semantic status colors (verify pos/neg on
  dark meet 4.5:1; never rely on color alone — pair with ▲/▼ icons and labels).
- Full keyboard nav; visible focus rings; `Dialog`/`Drawer` focus-trap + Esc.
- `useReducedMotion` disables chart fit-animations and transitions.
- Semantic HTML (`header/nav/main/section`), ARIA labels on icon-only controls,
  live regions for backtest progress and toasts.
- Charts: provide an accessible summary/data-table alternative for key report
  metrics (canvas is not screen-reader legible on its own).

### 7.5 Anti-template checklist (per surface)

- Editorial/asymmetric landing hero (not centered-headline + gradient blob).
- Bento report/dashboard grid with real hierarchy, not uniform cards.
- Designed hover/focus/active states on rows, tiles, and controls.
- Tabular numerals + semantic P/L color as a system, not an afterthought.
- Data-viz treated as part of the design system (shared tokens across canvas + UI).

---

## 8. Cross-Cutting Conventions

- **API envelope:** `ApiResponse<T> = { success: boolean; data: T | null; error: string | null; meta?: Pagination }`.
- **Error handling:** every query/mutation surfaces user-friendly messages;
  detailed context logged; never silently swallowed.
- **Loading discipline:** skeletons that match final layout (no CLS); optimistic
  only where safe.
- **File size:** many small files, ≤ ~400 lines typical; charts, forms, and
  tables decomposed into small units per the folder tree.
- **Performance budgets (targets):** landing JS < 150kb gz, app page < 300kb gz;
  charts dynamically imported and client-only; hero image/font preloaded only.

---

### Sources
- [TradingView Lightweight Charts](https://www.tradingview.com/lightweight-charts/) · [Docs](https://tradingview.github.io/lightweight-charts/docs) · [v5 release](https://www.tradingview.com/blog/en/tradingview-lightweight-charts-version-5-50837/) · [Series markers](https://tradingview.github.io/lightweight-charts/tutorials/how_to/series-markers) · [React example](https://tradingview.github.io/lightweight-charts/tutorials/react/simple)
- [Next.js Authentication guide](https://nextjs.org/docs/app/guides/authentication) · [WorkOS: Next.js App Router auth 2026](https://workos.com/blog/nextjs-app-router-authentication-guide-2026)
- [TanStack Query v5 Polling](https://tanstack.com/query/latest/docs/framework/react/guides/polling) · [Migrating to v5](https://tanstack.com/query/v5/docs/framework/react/guides/migrating-to-v5) · [Refresh token with React Query + Axios](https://dev.to/elmehdiamlou/efficient-refresh-token-implementation-with-react-query-and-axios-f8d)

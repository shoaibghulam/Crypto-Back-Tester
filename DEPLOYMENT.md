# Deployment & Running

Two ways to run the platform: **locally without Docker** (for development, what
you're doing now) and **with Docker Compose** (production-style, for later).

---

## Run locally without Docker (dev)

Two processes: FastAPI on `:8000`, Next.js on `:3000`. Next proxies `/api/*` to
the backend so the browser stays same-origin.

### 1. Backend
```bash
cd backend
python -m venv .venv                       # first time only
.venv/Scripts/activate                     # Windows (bash: source .venv/Scripts/activate)
pip install -r requirements.txt            # first time only
pip install --no-deps pandas-ta==0.4.71b0  # first time only (see requirements.txt note)

# create .env (see backend/.env.example) with a real JWT_SECRET_KEY, then:
python -m scripts.seed                      # seed indicator catalog + sample assets
uvicorn app.main:app --reload --port 8000   # http://localhost:8000/docs
```

### 2. Frontend (separate terminal)
```bash
cd frontend
npm install                 # first time only
cp .env.example .env.local  # first time only
npm run dev                 # http://localhost:3000
```

Open **http://localhost:3000** → register → build a strategy → run a backtest.

> **Candle data:** charts and backtests need OHLCV in the DB. Ingest some with
> the `ccxt`-based market-data service (needs internet). A one-off backfill
> helper can be run from a Python shell against `app.services.market_data`.

---

## Run with Docker Compose (production-style, future)

Requires Docker Desktop. Brings up PostgreSQL + backend + frontend + Nginx.

```bash
# from repo root
export JWT_SECRET_KEY="$(python -c 'import secrets;print(secrets.token_urlsafe(64))')"
docker compose up --build
```

- App: **http://localhost** (Nginx → frontend, `/api` → backend)
- Backend runs Alembic migrations on start, then Uvicorn (`--proxy-headers`).
- Data persists in the `db_data` volume.

### Components
| Service | Image/Build | Role |
|---------|-------------|------|
| `nginx` | nginx:alpine | TLS termination (add certs) + reverse proxy `/` and `/api` |
| `frontend` | `./frontend` (standalone Next.js) | UI |
| `backend` | `./backend` (Uvicorn) | API + engine |
| `db` | postgres:16 | Production database |

### Before a real deploy
- Set a strong `JWT_SECRET_KEY` (never the default).
- Add TLS certs + a 443 server block in `nginx/nginx.conf`; set HSTS.
- Generate the Alembic baseline migration (`alembic revision --autogenerate -m init`) and commit it.
- Move refresh tokens to httpOnly cookies; enable rate limiting; switch backtest
  execution to Celery workers (see docs/01, docs/02).
- Point the frontend at the deployed origin; lock CORS to the real domain.

# Expense Tracker API

A production-ready [FastAPI](https://fastapi.tiangolo.com) application for personal finance:

- **Track** daily and monthly expenses and income
- **Manage budgets** per category (or overall) per month, with live status and alerts
- **Analyze spending habits** with rule-based insights (spikes, recurring bills, weekday patterns, savings rate)
- **Predict future expenses** using time-series forecasting (statsmodels Holt-Winters) with confidence intervals
- **Chat** with an intelligent assistant powered by OpenAI, with a deterministic offline fallback

## Features

| Area | Endpoints |
|---|---|
| Auth (JWT, multi-user) | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me` |
| Categories | `GET/POST /api/v1/categories` |
| Transactions | `POST/GET/PATCH/DELETE /api/v1/transactions`, `GET /transactions/daily`, `/transactions/monthly`, `/transactions/stats` |
| Budgets | `POST/GET/PATCH/DELETE /api/v1/budgets`, `GET /api/v1/budgets/status` |
| Analytics | `GET /api/v1/analytics/summary`, `/analytics/categories`, `/analytics/trends`, `/analytics/insights` |
| Prediction | `GET /api/v1/predict/expenses?months=3` |
| Assistant | `POST /api/v1/chat` |
| System | `GET /health` |

Interactive API docs are served at `http://localhost:8000/docs`.

## Quick start

```bash
cp .env.example .env            # then edit JWT_SECRET_KEY and optionally OPENAI_API_KEY
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
uvicorn expensetracker.main:app --reload
```

Boot the server, then try it:

```bash
# 1. Register and grab a token
TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"me@example.com","password":"password123"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# 2. Record an expense
curl -s -X POST localhost:8000/api/v1/transactions -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"type":"expense","amount":42.50,"occurred_on":"2026-07-15","category_name":"Food & Dining"}'

# 3. Check budgets, insights, predictions, and chat
curl -s "localhost:8000/api/v1/budgets/status" -H "Authorization: Bearer $TOKEN"
curl -s "localhost:8000/api/v1/analytics/insights" -H "Authorization: Bearer $TOKEN"
curl -s "localhost:8000/api/v1/predict/expenses?months=3" -H "Authorization: Bearer $TOKEN"
curl -s -X POST localhost:8000/api/v1/chat -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"message":"How much did I spend this month?"}'
```

## Configuration

All settings are read from environment variables (see `.env.example`):

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./expense_tracker.db` | SQLAlchemy URL. Switch to Postgres with `postgresql+psycopg2://...` |
| `JWT_SECRET_KEY` | (dev only) | Signing key for JWTs. **Change in production** |
| `JWT_ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` | Token lifetime |
| `OPENAI_API_KEY` | unset | Enables LLM chat. Without it, `/chat` uses rule-based replies |
| `OPENAI_MODEL` | `gpt-4o-mini` | Model for the assistant |
| `CORS_ORIGINS` | localhost | Comma-separated list of allowed origins |
| `AUTO_CREATE_TABLES` | `true` | Dev convenience; set `false` when running Alembic migrations |

## Database

SQLite by default (zero setup). `DATABASE_URL` is the only change needed for PostgreSQL —
models, sessions, and queries are database-agnostic.

Schema changes are managed with Alembic:

```bash
alembic upgrade head          # apply migrations
alembic revision --autogenerate -m "description"   # create a migration after model changes
```

On startup, the app auto-creates tables from the ORM models when
`AUTO_CREATE_TABLES=true` (handy for development). In production, disable it and use
`alembic upgrade head`.

## Forecasting

`GET /predict/expenses` aggregates monthly expense totals and selects a model based on history:

- **≥ 6 months**: Holt-Winters (`ExponentialSmoothing` with additive trend)
- **3–5 months**: simple exponential smoothing
- **< 3 months**: naive trend projection
- **no data**: informative response

Prediction intervals are derived from the model (80% confidence band, simulation-based
for older statsmodels versions). Results are cached for 6 hours per user.

## Tests

```bash
pip install -e ".[dev]"
pytest
```

The suite uses an isolated in-memory SQLite database per test and covers auth,
transactions, budgets, analytics, forecasting, and the chat fallback.

## Deployment

### Docker

```bash
cp .env.example .env           # set JWT_SECRET_KEY, OPENAI_API_KEY
docker compose up --build      # runs migrations, then serves on :8000
```

### Production checklist

- Generate a strong `JWT_SECRET_KEY` (e.g. `python -c "import secrets; print(secrets.token_urlsafe(48))"`)
- Set `AUTO_CREATE_TABLES=false` and run `alembic upgrade head`
- Run behind a reverse proxy (Caddy/Nginx) with TLS, and set `CORS_ORIGINS` to your frontend origin
- For multi-worker scale-out, migrate to PostgreSQL (`DATABASE_URL`) — SQLite is single-writer
- Rate limiting for `/chat` is recommended if you expose it publicly

## Architecture

See [docs/architecture.md](docs/architecture.md) for a detailed walkthrough.

## Project layout

```
src/expensetracker/
├── main.py              # app factory, lifespan, health, error handlers
├── config.py            # pydantic-settings configuration
├── database.py          # engine / session / Base
├── models.py            # SQLAlchemy ORM models
├── schemas.py           # Pydantic request/response models
├── security.py          # bcrypt hashing + JWT
├── deps.py              # get_db, get_current_user, default categories
├── routers/             # auth, categories, transactions, budgets, analytics, predict, chat
├── services/            # analytics, forecasting, LLM, chat orchestration
└── utils/               # date/period helpers
tests/                   # pytest suite
alembic/                 # migrations
```

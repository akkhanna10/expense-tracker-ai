# Architecture

## Overview

Expense Tracker is a layered FastAPI application. Requests flow through routers
(HTTP concerns) into services (business logic) backed by a SQLAlchemy ORM and,
optionally, an OpenAI client.

```
Client ──▶ FastAPI routers ──▶ services ──▶ SQLAlchemy ORM ──▶ SQLite/PostgreSQL
                 │                 │
                 └──▶ Pydantic schemas (validation/serialization)
                 └──▶ LLM (OpenAI chat completions, graceful fallback)
```

## Layers

### `main.py` — composition root
`create_app()` builds the FastAPI app, wires CORS, exception handlers, the
`/health` probe, and registers routers under `API_V1_PREFIX` (default `/api/v1`).
A lifespan hook runs `Base.metadata.create_all()` when `AUTO_CREATE_TABLES=true`.

### `routers/` — HTTP layer
Thin controllers. They:
- parse/validate via Pydantic schemas,
- authorize via `get_current_user` (JWT bearer token),
- delegate to services for anything non-trivial,
- own simple CRUD and ownership checks (e.g. `_get_owned_transaction`).

### `services/` — business logic
- **`analytics_service.py`** — aggregation queries (daily/monthly totals, category
  breakdown, trends) plus the rule-based insight engine: spikes (> mean + 2σ),
  recurring expenses (same category+amount across ≥ 3 months), weekday patterns,
  month-over-month changes, savings rate, and budget overruns.
- **`forecast_service.py`** — monthly expense forecasting. Model selection depends
  on history depth: Holt-Winters (`ExponentialSmoothing`, ≥ 6 months),
  simple exponential smoothing (3–5), naive trend (< 3). Prediction intervals come
  from the fitted model (`get_prediction` on statsmodels ≥ 0.15, Monte-Carlo
  `simulate` otherwise) or from naive bands. Results are memoized per user for 6h.
- **`llm.py`** — thin OpenAI wrapper. Raises `LLMUnavailable` on any failure.
- **`chat_service.py`** — builds a live financial context snapshot for the user,
  sends it with a strict system prompt, and parses the model's JSON reply. If the
  LLM is unavailable, falls back to keyword-driven deterministic answers so
  `/chat` never errors.

### `models.py` — persistence
SQLAlchemy 2.0 typed declarative models:
- `User` — accounts; owns all other rows (cascade delete).
- `Category` — user-scoped, seeded with defaults on registration
  (Food & Dining, Transport, ..., Salary, Gift). Unique per `(user, name, type)`.
- `Transaction` — expense or income, `Numeric(12,2)` amount, date-indexed.
- `Budget` — optional category scoping; month stored as the first day of the month.
  A `NULL category_id` means an overall (whole-month) budget.

All multi-user queries are scoped by `user_id`, enforced both in router ownership
helpers and service queries.

## Key design decisions

1. **Synchronous SQLAlchemy sessions.** FastAPI runs sync endpoints in a
   threadpool, which avoids SQLite concurrency/locking pitfalls that commonly
   appear with async SQLite drivers. Moving to Postgres is a one-line config change.

2. **Dates over datetimes.** Transactions and budgets use `DATE`, matching the
   "daily/monthly tracking" domain and making timezone handling unambiguous.

3. **Monetary values.** Stored as `NUMERIC(12,2)` (exact), exposed as floats in API
   responses. Rounding is applied at the boundary (`round(x, 2)` on writes,
   `float()` on reads).

4. **Graceful degradation.** No `OPENAI_API_KEY`, network errors, or rate limits
   never break `/chat` or `/health` — they fall back to rule-based insights and
   report `llm_available: false`.

5. **Caching.** Forecasts are cached per user for 6 hours to avoid expensive model
   refits; `clear_cache()` is exposed for tests.

## Testing

`tests/` uses an in-memory SQLite engine (`StaticPool`) per test with
`get_db` overridden, so each test gets an isolated schema. Tests cover the HTTP
surface end-to-end: auth, transactions, budgets, analytics, prediction, and the
rule-based chat fallback.

## Deployment topology

- Docker image runs `alembic upgrade head` then `uvicorn` (see `docker-compose.yml`).
- SQLite file is persisted on a Docker volume; for multi-instance deployments,
  switch `DATABASE_URL` to PostgreSQL.
- `/health` performs a live DB connection check, suitable for container healthchecks.

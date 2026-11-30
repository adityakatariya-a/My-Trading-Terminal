# Trading Intelligence Platform

Personal, paper-only crypto trading research platform. Phases 0–3 are
implemented: the verified market-data engine, the design documents, the
frontend, and the authenticated backend domain layer (PostgreSQL + SQLAlchemy +
Alembic + JWT).

## Deployment Link

https://ideavo-project-cmx1tx9ou0hrko207tog.vercel.app/

you can preview this with the help of the above link

## Backend structure (phase 3)

```
backend/app/
├── api/
│   ├── deps.py            request-scoped service factories
│   └── routes/            thin HTTP handlers (auth, account, instruments,
│                          analysis, signals, risk, paper, analytics, market)
├── analysis/              pure indicators, scoring and the deterministic engine
├── db/                    declarative base, mixins, engine and session factory
├── models/                SQLAlchemy models for all 15 domain tables
├── schemas/               Pydantic request/response models
├── security/              scrypt password hashing and HS256 JWT helpers
├── services/              business logic: auth, accounts, instruments,
│                          analysis, signals, risk, paper, analytics,
│                          bootstrap, redis_cache, background tasks
└── main.py                app factory, middleware, routers, lifespan
```

Rules enforced in code: all money is integer minor units, all timestamps are
UTC, risk sizing is deterministic (never LLM-driven), a setup can never be
emitted without a stop on the correct side, and API keys are stored only as
fingerprints.

## Design documents (phase 1 — implemented)

| Doc | Contents |
| --- | --- |
| [docs/PRD.md](docs/PRD.md) | Product requirements, modules, roadmap, MVP acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, pipelines, database schema/ERD, security, deployment |
| [docs/API.md](docs/API.md) | REST endpoints, error codes, WebSocket events |
| [docs/FRONTEND.md](docs/FRONTEND.md) | Routes, components, UI states, design system |

## Architecture

```
Next.js (port 4000)                    FastAPI engine (127.0.0.1:8000)
┌─────────────────────────┐            ┌──────────────────────────────┐
│ Server components       │  server    │ /api/v1/health               │
│ /api/engine/[...path]   │ ─────────► │ /api/v1/market/*             │
│  (BFF, injects token)   │  fetch     │ /api/v1/auth/*               │
│                         │            │ /api/v1/account/*            │
│                         │            │ /api/v1/instruments/*        │
│                         │            │ /api/v1/analysis/*           │
│                         │            │ /api/v1/signals/*            │
│                         │            │ /api/v1/risk/*               │
│                         │            │ /api/v1/paper/*              │
│                         │            │ /api/v1/analytics            │
│                         │            │                              │
│                         │            │ Coinbase ──► Kraken fallback │
│                         │            │ Postgres + optional Redis    │
└─────────────────────────┘            └──────────────────────────────┘
```

- The engine binds to loopback only and requires `x-engine-token` on `/api/*`
  except `/api/v1/auth/*` (login/register must work before a token exists).
- User endpoints additionally require `Authorization: Bearer <JWT>`.
- Logout revokes the server-side session, so the token stops working at once.
- The browser never receives the engine token, database URL or LLM key.
- No mock data path exists. When no provider returns verified data the API
  responds `503` with `data_status: "unavailable"` and the UI shows nothing.
- Redis is optional: set `REDIS_URL` to accelerate caching; otherwise the
  Postgres TTL cache is used, and runtime Redis failures fall back automatically.

## Setup

Prerequisites: Python 3.11+, Bun, a PostgreSQL database (Neon works).

```bash
bun install
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-dev.txt
cp .env.example .env          # then fill in DATABASE_URL and ENGINE_API_TOKEN
bun run backend:migrate
```

Run both processes:

```bash
bun run backend   # FastAPI on 127.0.0.1:8000
bun run dev       # Next.js on port 4000
```

If the sandbox Python lacks `ensurepip`, bootstrap pip once:

```bash
curl -sSL https://bootstrap.pypa.io/get-pip.py -o /tmp/get-pip.py
backend/.venv/bin/python /tmp/get-pip.py
```

## Data provenance

| Status | Meaning |
| --- | --- |
| `live` | Last candle is within two candle intervals of now |
| `delayed` | Verified but older than the live threshold |
| `historical` | Stored/backtest data (reserved for later phases) |
| `unavailable` | No provider returned valid data; nothing is served |

Candles are validated before use: finite OHLCV, high/low consistency, no
duplicates, future timestamps dropped, gaps and partial history surfaced as
warnings. Series older than five intervals trigger failover.

## Commands

| Command | Purpose |
| --- | --- |
| `bun run backend` | Start the FastAPI engine |
| `bun run backend:dev` | Start with reload |
| `bun run backend:test` | Run pytest (48 tests) |
| `bun run backend:migrate` | Apply Alembic migrations |
| `bun run typecheck` | TypeScript check |

## Current limitations

- No Redis server ships with this sandbox; caching uses Postgres unless
  `REDIS_URL` is set, in which case Redis is used with automatic fallback.
- No Docker/compose yet (phase 7). The engine is a local process.
- Paper trading only. No real order execution and no exchange credentials are
  stored — `api_connections` keeps only a SHA-256 fingerprint of a key.
- Coinbase paginates at 300 candles per request; Kraken returns at most 720.
- Fees, spread and slippage are applied by the analysis/risk engine. With
  Coinbase taker fees most 1-minute scalps correctly resolve to `no_trade`.
- AI narration is not implemented; `/health` reports `llm_configured: false`
  and no commentary is invented. The LLM never computes risk numbers.
- Registration is open by default (`ALLOW_REGISTRATION=true`); disable it once
  your accounts exist.

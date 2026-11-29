# Trading Intelligence Platform

Personal, paper-only crypto trading research platform. Phase 0 (foundation and
verified market-data layer) is implemented; the Phase 1 design documents below
are awaiting approval before any further code is written.

## Design documents (phase 1 — awaiting approval)

| Doc | Contents |
| --- | --- |
| [docs/PRD.md](docs/PRD.md) | Product requirements, modules, roadmap, MVP acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, pipelines, database schema/ERD, security, deployment |
| [docs/API.md](docs/API.md) | REST endpoints, error codes, WebSocket events |
| [docs/FRONTEND.md](docs/FRONTEND.md) | Routes, components, UI states, design system |

## Architecture (phase 0 — implemented)

```
Next.js (port 4000)                    FastAPI engine (127.0.0.1:8000)
┌─────────────────────────┐            ┌──────────────────────────────┐
│ Server components       │  server    │ /api/v1/health               │
│ /api/engine/[...path]   │ ─────────► │ /api/v1/market/candles       │
│  (BFF, injects token)   │  fetch     │ /api/v1/market/ticker        │
└─────────────────────────┘            │ /api/v1/market/providers     │
                                       │ /api/v1/market/watchlist     │
                                       │                              │
                                       │ Coinbase ──► Kraken fallback │
                                       │ Postgres TTL cache + history │
                                       └──────────────────────────────┘
```

- The engine binds to loopback only and requires `x-engine-token` on `/api/*`.
- The browser never receives the engine token, database URL or LLM key.
- No mock data path exists. When no provider returns verified data the API
  responds `503` with `data_status: "unavailable"` and the UI shows nothing.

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
| `bun run backend:test` | Run pytest (20 tests) |
| `bun run backend:migrate` | Apply Alembic migrations |
| `bun run typecheck` | TypeScript check |

## Phase 0 limitations

- No Redis in this sandbox; TTL caching uses Postgres. Swap `PostgresCache`
  for a Redis implementation later without touching the service.
- No Docker/compose yet (phase 7). The engine is a local process.
- No user authentication on the Next app yet; the preview URL is effectively
  the access boundary. Add auth before exposing real data broadly.
- Coinbase paginates at 300 candles per request; Kraken returns at most 720.
- Fees, spread and slippage are surfaced (spread) but not yet applied to
  trade setups — that belongs to the analysis engine.
- AI narration is not implemented; `/health` reports `llm_configured: false`
  and no commentary is invented.
- No order execution. Execution mode is hard-coded to `paper`.

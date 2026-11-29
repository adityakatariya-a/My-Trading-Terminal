# API & WebSocket Specification

| Field | Value |
| --- | --- |
| Version | v1 (REST `/api/v1`) · WS `/ws/v1` |
| Status | Design — awaiting approval |
| Companion docs | [PRD](./PRD.md) · [Architecture](./ARCHITECTURE.md) |

---

## 0. Conventions

### 0.1 Base paths

| Surface | Path | Reachable from browser |
| --- | --- | --- |
| Next BFF (browser-facing) | `/api/engine/*`, `/api/app/*` | yes, same-origin |
| FastAPI engine (internal) | `http://127.0.0.1:8000/api/v1/*` | no — loopback + `x-engine-token` |
| WebSocket (browser-facing) | `/ws` (Next proxy → engine `/ws/v1`) | yes |

Browser code never calls the engine directly. The BFF injects
`x-engine-token` and the session identity.

### 0.2 Authentication

| Surface | Mechanism |
| --- | --- |
| Browser → Next | httpOnly session cookie (`ti_session`), SameSite=Lax, Secure in prod |
| Next → engine | `x-engine-token` header (constant-time compare) |
| Engine → engine (worker) | same token over loopback |
| WS | session cookie on upgrade; engine validates via BFF-forwarded identity |

Unauthenticated requests to account-scoped routes return `401 UNAUTHORIZED`.
Cross-account access returns `404 NOT_FOUND` (never `403`, to avoid enumeration).

### 0.3 Money and decimal representation

| Domain | Encoding | Example |
| --- | --- | --- |
| Account money (capital, P&L, fees, limits) | integer **minor units** + currency | `{"amount_minor": 50000000, "currency": "INR"}` (₹5,00,000) |
| Trading prices, sizes, ratios (setups, orders, fills, positions, risk, analytics) | **decimal string** | `"entry": "58800.00"`, `"size": "0.13450000"` |
| Market data (candles, ticker) | JSON number | `"open": 58862.77` |

Rationale: market data is display/chart-grade and benefits from numeric JSON;
anything that touches an order, a balance, or risk uses exact decimal strings or
integer minor units so no binary-float rounding can enter the ledger. Clients must
parse decimal strings with a Decimal type, never `parseFloat`, for accounting.

### 0.4 Error envelope

```json
{
  "error": {
    "code": "RISK_DAILY_LIMIT_REACHED",
    "message": "Daily loss limit reached; new entries are blocked.",
    "details": { "limit_minor": 1000000, "used_minor": 1043000 }
  },
  "request_id": "req_01HZX...",
  "data_status": "unavailable"
}
```

`data_status` appears only where market data is relevant. `request_id` is always
present and matches server logs.

### 0.5 Error codes

| Code | HTTP | Meaning |
| --- | --- | --- |
| `UNAUTHORIZED` | 401 | Missing/invalid session or engine token |
| `FORBIDDEN` | 403 | Authenticated but action not permitted |
| `NOT_FOUND` | 404 | Resource missing or not owned by caller |
| `VALIDATION_ERROR` | 422 | Schema/business validation failed |
| `UNSUPPORTED_SYMBOL` | 422 | Symbol not `BASE-QUOTE` or not tradable |
| `UNSUPPORTED_TIMEFRAME` | 422 | Timeframe outside 1m/3m/5m/15m/1h |
| `INSUFFICIENT_HISTORY` | 422 | Not enough closed candles for warmup |
| `MARKET_DATA_UNAVAILABLE` | 503 | No provider returned valid data |
| `DATA_STALE` | 409 | Data exists but exceeds freshness SLA |
| `PROVIDER_RATE_LIMITED` | 429 | Upstream provider throttled |
| `EDGE_BELOW_COSTS` | 200 (in body) | Setup rejected by net-edge gate — not an error |
| `RISK_DAILY_LIMIT_REACHED` | 409 | Daily loss limit breached |
| `RISK_WEEKLY_LIMIT_REACHED` | 409 | Weekly loss limit breached |
| `RISK_KILL_SWITCH` | 409 | Operator kill switch active |
| `RISK_INVALID_SETUP` | 422 | Missing/invalid stop or targets |
| `POSITION_STATE_INVALID` | 409 | Illegal state transition |
| `IDEMPOTENCY_CONFLICT` | 409 | `client_order_id` reused with different payload |
| `AI_UNAVAILABLE` | 200 (in body) | Fallback explanation served |
| `LLM_BUDGET_EXHAUSTED` | 200 (in body) | Daily AI budget hit; fallback served |
| `ENGINE_UNAVAILABLE` | 503 | Engine not reachable (BFF-generated) |
| `ENGINE_TIMEOUT` | 504 | Engine exceeded timeout (BFF-generated) |

**Design rule:** "no trade" and "AI unavailable" are *successful* responses with
`200` and explicit status fields, because they are expected product states, not
failures.

### 0.6 Pagination, filtering, idempotency

- Cursor pagination: `?limit=50&cursor=<opaque>` → `{items, next_cursor, has_more}`.
- Filters are explicit query params; unknown params are rejected (422).
- State-changing POSTs accept `Idempotency-Key` header; replays return the original
  result; payload mismatch → `409 IDEMPOTENCY_CONFLICT`.
- Rate limits (per session): analysis 30/min, scan 6/min, orders 60/min,
  reads 300/min. Exceeded → `429` with `Retry-After`.

---

## 1. Account & configuration

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/account` | Account, currency, capital, display settings |
| `PATCH` | `/account` | Update name, display currency, capital (audited) |
| `GET` | `/account/risk-profile` | Active risk limits + version history summary |
| `PUT` | `/account/risk-profile` | Create a new risk-profile version |
| `GET` | `/account/risk-profile/history` | All versions with actor + timestamp |
| `POST` | `/account/kill-switch` | Enable/disable new entries |

`PUT /account/risk-profile` request:

```json
{
  "risk_per_trade_bps": 50,
  "max_leverage_bps": 10000,
  "daily_loss_limit": { "amount_minor": 1000000, "currency": "INR" },
  "weekly_loss_limit": { "amount_minor": 2500000, "currency": "INR" },
  "max_positions": 3,
  "max_symbol_positions": 1,
  "max_notional": { "amount_minor": 50000000, "currency": "INR" },
  "min_rr": "1.2",
  "max_spread_bps": "5",
  "min_net_edge_bps": "20",
  "min_score": 65
}
```

Server-side hard caps (cannot be exceeded regardless of request):
`risk_per_trade_bps ≤ 200`, `max_leverage_bps ≤ 30000`, `max_positions ≤ 10`.

---

## 2. Instruments, universes, watchlist

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/instruments` | List tradable instruments (`?asset_class=crypto`) |
| `GET` | `/instruments/{symbol}` | One instrument incl. tick/step/min-notional |
| `GET` | `/universes` | Scan universes |
| `GET` | `/universes/{id}` | Universe with members |
| `PATCH` | `/universes/{id}` | Enable/disable members |
| `GET` | `/watchlist` | Operator watchlist (symbols + notes) |
| `POST` | `/watchlist` | Add symbol |
| `DELETE` | `/watchlist/{symbol}` | Remove symbol |

---

## 3. Market data

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/market/candles` | OHLCV series |
| `GET` | `/market/ticker` | Bid/ask/last + spread |
| `GET` | `/market/snapshot` | Ticker + latest candles + FX in one call |
| `GET` | `/market/fx` | FX rate(s) with provenance |
| `GET` | `/market/providers` | Provider health (`?probe=true` for live probe) |
| `GET` | `/market/data-quality` | Recent gaps/stale events |

`GET /market/candles?symbol=BTC-USD&timeframe=3m&limit=200`

```json
{
  "symbol": "BTC-USD",
  "timeframe": "3m",
  "timeframe_seconds": 180,
  "provider": "coinbase",
  "data_status": "live",
  "cached": false,
  "cache_age_seconds": null,
  "fetched_at": "2026-11-29T12:54:48Z",
  "derived": true,
  "derivation": "resample_1m",
  "source_timeframe_seconds": 60,
  "candles": [
    { "open_time": "2026-11-29T12:51:00Z", "open": 58862.77, "high": 58894.0,
      "low": 58847.48, "close": 58887.02, "volume": 1.43489256, "is_final": true }
  ],
  "warnings": []
}
```

`GET /market/ticker?symbol=BTC-USD`

```json
{
  "symbol": "BTC-USD", "provider": "coinbase", "data_status": "live",
  "cached": false, "cache_age_seconds": null, "fetched_at": "2026-11-29T12:54:49Z",
  "bid": 58805.74, "ask": 58805.75, "last": 58805.74, "volume_24h": 4242.2288576,
  "spread": 0.01, "spread_bps": 0.0017, "warnings": []
}
```

`GET /market/fx?base=USD&quote=INR`

```json
{
  "base": "USD", "quote": "INR", "rate": "92.9446",
  "provider": "open.er-api.com", "as_of": "2026-11-29T00:02:31Z",
  "fetched_at": "2026-11-29T12:50:00Z", "data_status": "delayed",
  "age_hours": 12.9, "usable_for_new_entries": true
}
```

---

## 4. Analysis (manual)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/analysis` | Run full analysis for one symbol/timeframe |
| `GET` | `/analysis/{id}` | Retrieve a stored analysis run |
| `GET` | `/analysis/{id}/indicators` | Indicator snapshot with warmup status |
| `GET` | `/analysis/{id}/structure` | Structure findings with candle indices |

`POST /analysis`

```json
{ "symbol": "BTC-USD", "timeframe": "5m", "include_ai": false }
```

Response (`200`) — the core contract:

```json
{
  "analysis_id": "an_01HZX...",
  "symbol": "BTC-USD",
  "timeframe": "5m",
  "as_of_candle": "2026-11-29T12:50:00Z",
  "data_status": "live",
  "provider": "coinbase",
  "engine_version": "0.2.0",
  "indicator_set_version": "1.0.0",
  "data_snapshot_hash": "sha256:9f2c...",
  "config_hash": "sha256:41ab...",
  "decision": "long_setup",
  "no_trade_reasons": [],
  "setup": {
    "setup_id": "st_01HZX...",
    "strategy": { "key": "ema_pullback", "version": "1.0.0" },
    "direction": "long",
    "entry": "58800.00",
    "stop_loss": "58600.00",
    "take_profits": [
      { "label": "TP1", "price": "59050.00", "rr": "1.25", "size_pct": 50 },
      { "label": "TP2", "price": "59300.00", "rr": "2.50", "size_pct": 30 },
      { "label": "TP3", "price": "59550.00", "rr": "3.75", "size_pct": 20 }
    ],
    "risk_reward": { "to_tp1": "1.25", "to_tp2": "2.50", "to_tp3": "3.75" },
    "score": 78,
    "score_components": {
      "trend": 17, "structure": 16, "momentum": 12,
      "volume": 11, "volatility": 8, "cost_efficiency": 7, "data_quality": 7
    },
    "costs": {
      "fee_bps": "60", "spread_bps": "0.0017", "slippage_bps": "2",
      "round_trip_bps": "122.0017", "net_edge_to_tp1_bps": "128.0"
    },
    "expires_at": "2026-11-29T13:05:00Z",
    "status": "actionable"
  },
  "risk": {
    "approved": true,
    "approved_size": "0.09150000",
    "notional": { "amount_minor": 49995000, "currency": "INR" },
    "risk_amount": { "amount_minor": 170040, "currency": "INR" },
    "effective_risk_bps": 34,
    "leverage_bps": 9999,
    "binding_limit": "max_leverage",
    "reasons": ["size_capped_by_max_leverage"]
  },
  "explanation": null
}
```

NO TRADE response:

```json
{
  "decision": "no_trade",
  "no_trade_reasons": [
    { "code": "EDGE_BELOW_COSTS", "detail": "net edge 18 bps < required 20 bps" },
    { "code": "SPREAD_TOO_WIDE", "detail": "spread 7.2 bps > max 5 bps" }
  ],
  "setup": null,
  "risk": null
}
```

---

## 5. Scans

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/scans` | Start a scan |
| `GET` | `/scans` | List scans (paginated) |
| `GET` | `/scans/{id}` | Scan status + stats |
| `POST` | `/scans/{id}/cancel` | Cancel (partial results retained) |
| `GET` | `/scans/{id}/results` | Ranked setups or per-symbol NO TRADE reasons |
| `GET` | `/scans/latest` | Most recent completed scan |

`POST /scans`

```json
{
  "universe_id": "un_core_crypto",
  "timeframes": ["5m", "15m"],
  "min_score": 65,
  "include_ai": false
}
```

Response `202`:

```json
{ "scan_id": "sc_01HZX...", "status": "running", "started_at": "2026-11-29T13:00:00Z" }
```

`GET /scans/{id}/results`

```json
{
  "scan_id": "sc_01HZX...", "status": "completed",
  "stats": {
    "symbols": 8, "timeframes": 2, "evaluated": 16,
    "setups": 2, "no_trade": 14, "errors": 0, "duration_ms": 8420
  },
  "setups": [
    { "setup_id": "st_01HZY...", "symbol": "ETH-USD", "timeframe": "5m",
      "direction": "long", "score": 81, "rr_to_tp2": "2.50",
      "entry": "3012.40", "stop_loss": "2998.10", "data_status": "live" }
  ],
  "no_trade": [
    { "symbol": "BTC-USD", "timeframe": "5m",
      "reasons": [{ "code": "EDGE_BELOW_COSTS", "detail": "18 bps < 20 bps" }] }
  ]
}
```

---

## 6. Setups

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/setups` | List (`?status=actionable&symbol=&since=`) |
| `GET` | `/setups/{id}` | Full setup with risk assessment + explanation |
| `POST` | `/setups/{id}/explain` | Generate/refresh AI explanation (cached) |
| `POST` | `/setups/{id}/dismiss` | Mark dismissed with reason |
| `POST` | `/setups/{id}/execute` | Create a paper order from the setup |
| `POST` | `/setups/{id}/revalidate` | Re-run risk against current prices/limits |

`POST /setups/{id}/execute`

```json
{ "size_pct": 100, "entry_type": "market" }
```

- Re-runs risk in the same transaction as order creation.
- Rejects if the setup expired, price moved beyond `max_chase_bps` (default 10),
  or any limit is now breached.
- Response: `{ "order_id": "...", "risk": {...}, "position_id": null }`.

---

## 7. Risk

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/risk/evaluate` | Full deterministic trade plan for a hypothetical setup |
| `POST` | `/risk/position-size` | Deterministic size from capital, risk bps, stop distance |
| `POST` | `/risk/validate` | Lightweight check of a hypothetical trade against every limit |
| `GET` | `/risk/exposure` | Open notional, open risk and per-symbol buckets |

`POST /risk/evaluate`

All fields except `symbol`, `direction` and `entry` are optional. When `stop` is
omitted and `use_structure_stop` is true the stop is derived from the supplied
structure (`swing_low`/`support`/`strategy_invalidation` minus an ATR buffer for
longs, mirrored for shorts). The engine sizes the position unless `size` is
given, in which case that exact quantity is validated.

```json
{
  "symbol": "BTC-USD", "direction": "long",
  "entry": 100000, "stop": 99000,
  "swing_low": 99500, "atr": 800,
  "resistance": 103000, "swing_high": 105000,
  "spread_bps": 2, "data_age_seconds": 3
}
```

The response is the complete plan. `validation_status` is `approved` or
`rejected`; rejections still return every computed number plus a `violations[]`
list so the UI can explain *why* there is no trade.

```json
{
  "entry": 100000.0, "stop_loss": 99000.0,
  "tp1": 103000.0, "tp2": 105000.0, "tp3": 105500.0,
  "risk_amount": 250.0, "position_size": 0.00120412,
  "estimated_fees": 133.63, "estimated_slippage": 4.45,
  "max_loss": 249.99, "potential_profit": 559.58,
  "risk_reward": 5.0, "margin_required": 11191.65,
  "leverage_used": 0.22, "validation_status": "approved",
  "violations": []
}
```

Rejection codes: `STOP_MISSING`, `STOP_WRONG_SIDE`, `INVALID_PRICE`,
`PRICE_NOT_ON_TICK`, `POSITION_SIZE_EXCEEDS_RISK`, `MIN_LOT_VIOLATION`,
`MIN_NOTIONAL_VIOLATION`, `DAILY_LOSS_LIMIT`, `WEEKLY_LOSS_LIMIT`,
`MAX_POSITIONS`, `MAX_CONSECUTIVE_LOSSES`, `PORTFOLIO_EXPOSURE`,
`INSUFFICIENT_MARGIN`, `STALE_DATA`, `SPREAD_TOO_WIDE`, `RR_BELOW_MIN`,
`MISSING_CONTRACT_INFO`, `KILL_SWITCH`.

`risk_basis` (`costs` default, or `price`) selects whether the per-trade risk
gate compares the cost-inclusive max loss or only the distance to the stop.

---

## 8. Paper trading

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/paper/account` | Balances, equity, unrealised P&L |
| `GET` | `/paper/positions` | Open positions (`?include_closed=false`) |
| `GET` | `/paper/positions/{id}` | Position detail with fills |
| `POST` | `/paper/positions/{id}/close` | Close all or a fraction |
| `PATCH` | `/paper/positions/{id}/stop` | Move stop (never widen beyond entry risk) |
| `POST` | `/paper/orders` | Place order directly (requires risk approval) |
| `GET` | `/paper/orders` | Order history |
| `GET` | `/paper/orders/{id}` | Order + fills |
| `DELETE` | `/paper/orders/{id}` | Cancel pending order |
| `GET` | `/paper/ledger` | Append-only ledger |
| `POST` | `/paper/reset` | Archive + reset (requires `confirm: true`) |

`POST /paper/orders` requires `Idempotency-Key`. Response `201`:

```json
{
  "order_id": "or_01HZX...",
  "status": "filled",
  "position_id": "po_01HZX...",
  "fills": [
    { "price": "58812.40", "qty": "0.09150000", "fee_minor": 3230,
      "spread_cost_minor": 1, "slippage_bps": "2", "liquidity": "taker" }
  ]
}
```

`POST /paper/positions/{id}/close`

```json
{ "size_pct": 50, "reason": "manual" }
```

Rejections: `POSITION_STATE_INVALID`, `MARKET_DATA_UNAVAILABLE`, `DATA_STALE`,
`RISK_KILL_SWITCH`.

---

## 9. Journal

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/journal` | List entries (`?trade_id=&tag=&from=&to=`) |
| `POST` | `/journal` | Create entry |
| `PATCH` | `/journal/{id}` | Update notes/tags/emotion |
| `DELETE` | `/journal/{id}` | Soft delete |

---

## 10. Analytics

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/analytics/performance` | Headline metrics + sample size |
| `GET` | `/analytics/equity-curve` | Realised vs marked equity series |
| `GET` | `/analytics/breakdown` | By strategy/timeframe/symbol/session/score |
| `GET` | `/analytics/r-distribution` | R-multiple histogram + MAE/MFE |
| `GET` | `/analytics/export` | CSV/JSON export of trades |

`GET /analytics/performance?from=2026-11-01&to=2026-11-29`

```json
{
  "period": { "from": "2026-11-01", "to": "2026-11-29" },
  "sample_size": 24,
  "statistical_warning": "n < 30 — treat metrics as indicative",
  "metrics": {
    "net_pnl": { "amount_minor": 4821500, "currency": "INR" },
    "win_rate": "0.5417", "profit_factor": "1.83", "expectancy_r": "0.21",
    "avg_win_r": "1.42", "avg_loss_r": "-0.87", "payoff": "1.63",
    "max_drawdown": { "amount_minor": -2100000, "currency": "INR" },
    "trades": 24, "wins": 13, "losses": 11
  }
}
```

---

## 11. Backtesting

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/backtests` | Start a backtest |
| `GET` | `/backtests` | List runs |
| `GET` | `/backtests/{id}` | Status + metrics + reproducibility hashes |
| `GET` | `/backtests/{id}/trades` | Trade list (paginated) |
| `GET` | `/backtests/{id}/equity-curve` | Equity series |
| `POST` | `/backtests/{id}/cancel` | Cancel |

`POST /backtests`

```json
{
  "strategy_config_id": "sg_01HZX...",
  "symbols": ["BTC-USD", "ETH-USD"],
  "timeframe": "5m",
  "period": { "start": "2026-08-01", "end": "2026-11-01" },
  "initial_capital": { "amount_minor": 50000000, "currency": "INR" },
  "cost_model": { "fee_bps": "26", "slippage_bps": "2", "apply_spread": true }
}
```

Response `202` with `run_id`; completion streams via WS `backtest.progress`.

---

## 12. System

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/healthz` | Liveness only (no auth) |
| `GET` | `/health` | DB, providers, LLM config, execution mode |
| `GET` | `/version` | Engine + indicator set + prompt versions |
| `GET` | `/audit` | Audit log (paginated) |

---

## 13. WebSocket specification

### 13.1 Connection

```
wss://<host>/ws?topics=market.ticker:BTC-USD,scan.progress,system.health&since=<seq>
```

- Auth: session cookie on the upgrade; engine validates via BFF.
- `topics` is a comma-separated list of `topic` or `topic:filter`.
- `since` resumes after a sequence number (best-effort replay from a 60 s buffer).
- Server sends `hello` immediately after connect.

### 13.2 Envelope (all messages)

```json
{
  "v": 1,
  "seq": 1042,
  "ts": "2026-11-29T13:00:02.431Z",
  "type": "market.ticker",
  "topic": "market.ticker:BTC-USD",
  "payload": { }
}
```

`seq` is monotonic per connection. Clients detect gaps and re-subscribe with `since`.

### 13.3 Client → server

| Type | Payload | Purpose |
| --- | --- | --- |
| `subscribe` | `{ "topics": ["market.candles:BTC-USD:1m"] }` | Add topics |
| `unsubscribe` | `{ "topics": ["..."] }` | Remove topics |
| `ping` | `{}` | Liveness |

### 13.4 Server → client events

| Type | Topic pattern | Payload |
| --- | --- | --- |
| `hello` | — | `{ "connection_id", "server_time", "topics", "engine_version" }` |
| `market.ticker` | `market.ticker:{symbol}` | Same shape as `GET /market/ticker`, plus `seq` |
| `market.candle` | `market.candles:{symbol}:{tf}` | `{ symbol, timeframe, candle, is_final, data_status, derived }` |
| `market.provider` | `market.provider` | `{ provider, status, latency_ms, checked_at, error }` |
| `scan.started` | `scan.{scan_id}` | `{ scan_id, universe_id, timeframes, started_at }` |
| `scan.progress` | `scan.{scan_id}` | `{ scan_id, completed, total, current: {symbol, timeframe}, status }` |
| `scan.item` | `scan.{scan_id}` | `{ scan_id, symbol, timeframe, decision, candidate_count, reasons[] }` |
| `scan.completed` | `scan.{scan_id}` | `{ scan_id, stats, finished_at }` |
| `scan.failed` | `scan.{scan_id}` | `{ scan_id, error: {code, message} }` |
| `setup.new` | `setups` | Full setup summary (not the AI text) |
| `setup.updated` | `setups` | `{ setup_id, status, reason }` |
| `setup.expired` | `setups` | `{ setup_id, expired_at }` |
| `ai.ready` | `setups` | `{ setup_id, source: "llm"|"fallback", summary }` |
| `risk.state` | `risk` | `{ daily: {...}, weekly: {...}, blocked, reasons[] }` |
| `risk.blocked` | `risk` | `{ code, message, details }` |
| `order.filled` | `paper` | `{ order_id, position_id, fills[] }` |
| `order.rejected` | `paper` | `{ order_id, code, message }` |
| `position.opened` | `paper` | Position summary with stop/targets |
| `position.updated` | `paper` | `{ position_id, mark_price, unrealised, mae_r, mfe_r }` |
| `position.closed` | `paper` | `{ position_id, trade_id, net_pnl, r_multiple, exit_reason }` |
| `backtest.progress` | `backtest.{run_id}` | `{ run_id, processed, total, equity_point }` |
| `backtest.completed` | `backtest.{run_id}` | `{ run_id, metrics, finished_at }` |
| `system.health` | `system.health` | `{ status, database, providers[], llm_configured }` |
| `error` | — | `{ code, message, topic? }` |

### 13.5 Reliability

- Heartbeat: server `ping` frame every 25 s; client must reply within 10 s or the
  connection is closed (code `4408`).
- Backpressure: per-connection queue cap (default 1000); on overflow the server
  drops the oldest **coalescable** events (tickers, marks) and sends
  `{type: "error", payload: {code: "SLOW_CONSUMER"}}`.
- Reconnect: exponential backoff with jitter (1 s → 30 s cap), resubscribe with
  `since=last_seq`.
- Tick updates are coalesced to at most 4 Hz per symbol.
- No secrets or raw provider payloads are ever sent over WS.

---

## 14. TypeScript contract (shared, generated)

`src/lib/engine/types.ts` mirrors these models. Phase 2 will generate TS types from
the FastAPI OpenAPI schema in CI and fail the build on drift.

Core types to add:

```ts
export type Decision = "long_setup" | "short_setup" | "no_trade";
export type SetupStatus = "actionable" | "expired" | "executed" | "dismissed";
export interface Money { amount_minor: number; currency: "INR" | "USD"; }
export interface TakeProfit { label: "TP1"|"TP2"|"TP3"; price: string; rr: string; size_pct: number; }
export interface Setup { /* matches §4 */ }
export interface RiskAssessment { /* matches §4 risk */ }
export interface NoTradeReason { code: string; detail: string; }
```

Decimal strings must be parsed with a decimal library for arithmetic and rendered
as-is otherwise. Never `Number()` a price that feeds an order.

---

## 15. Implemented API (Phase 3)

The endpoints below are live on the FastAPI engine. All paths are prefixed with
`/api/v1`. Unless stated otherwise they require both `x-engine-token` (injected
by the Next BFF) and `Authorization: Bearer <access_token>`.

### 15.1 Authentication

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/auth/register` | engine token only | Create user + default account settings |
| POST | `/auth/login` | engine token only | Verify credentials, create session, return JWT |
| POST | `/auth/logout` | JWT | Revoke the current session (`jti`) |
| GET | `/auth/me` | JWT | Current user profile |

`POST /auth/login` returns:

```json
{ "access_token": "<jwt>", "token_type": "bearer",
  "expires_at": "2026-01-01T00:00:00Z", "user": { "...": "..." } }
```

Logout sets `revoked_at` on the server-side `auth_sessions` row, so the token is
rejected immediately (`401 UNAUTHORIZED`) rather than at expiry.

### 15.2 Account

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/account/capital` | Current capital in minor units + version |
| PUT | `/account/capital` | Replace capital (`capital_minor`) |
| GET | `/account/settings` | Full risk configuration |
| PUT | `/account/settings` | Partial update; increments `version` |

All balances are integer minor units (paise). Risk percentages are basis points
(1 bps = 0.01%). Updates are optimistic-concurrency safe via `version`.

### 15.3 Markets

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/instruments` | List catalogue (`q` filters) |
| GET | `/instruments/search` | Search by symbol / asset / name |
| GET | `/instruments/snapshots` | Latest stored snapshot per symbol |
| GET | `/instruments/{symbol}/snapshot` | Fetch + store a fresh best bid/ask |
| GET | `/instruments/{symbol}/candles` | Stored candles, else a provider fetch |

Candle responses carry `source` (`db` or `engine`) and `data_status`
(`live` / `delayed` / `historical` / `unavailable`). No data is ever invented.

### 15.4 Analysis

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/analysis/run` | Run the deterministic engine on a symbol/timeframe |
| GET | `/analysis/history` | Recent analyses (`symbol`, `limit`) |
| GET | `/analysis/{analysis_id}` | One stored analysis |

Each result stores the indicator snapshot, structure, levels, `no_trade_reasons`
and a `data_snapshot_hash`. When no valid opportunity exists the decision is
`no_trade` and the reasons are always populated.

### 15.5 Signals

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/signals` | Create from `analysis_id` or explicit levels |
| GET | `/signals` | List (`status`, `symbol`, `limit`) |
| GET | `/signals/{signal_id}` | One signal |
| PATCH | `/signals/{signal_id}/status` | `active`/`executed`/`expired`/`invalidated` |

A signal created from an analysis inherits its frozen entry, stop, targets and
size; an analysis that produced `no_trade` cannot become a signal (`409`).

### 15.6 Risk

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/risk/evaluate` | Full Phase 6 plan (stop, TP1–3, sizing, fees, margin, R:R) |
| POST | `/risk/position-size` | Deterministic size from capital, risk bps, stop distance |
| POST | `/risk/validate` | Check a hypothetical trade against every limit |
| GET | `/risk/exposure` | Open notional, open risk and per-symbol buckets |

`/risk/validate` uses the legacy violation codes `KILL_SWITCH`, `STOP_SIDE`,
`SCORE_BELOW_MIN`, `EDGE_BELOW_COSTS`, `SPREAD_TOO_WIDE`, `RR_BELOW_MIN`,
`RISK_ABOVE_LIMIT`, `LEVERAGE_EXCEEDED`, `MAX_POSITIONS`,
`MAX_SYMBOL_POSITIONS`. `/risk/evaluate` uses the engine codes listed in §7.

### 15.7 Paper trading and journal

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/paper/trades` | Open from `signal_id` or explicit levels (size optional) |
| GET | `/paper/trades` | List (`status`, `limit`) |
| GET | `/paper/trades/{trade_id}` | One trade |
| PATCH | `/paper/trades/{trade_id}` | Adjust stop / targets / notes (open only) |
| POST | `/paper/trades/{trade_id}/close` | Close at a price and compute P&L + R |
| POST | `/paper/journal` | Attach a journal entry (one per trade) |
| GET | `/paper/journal` | List journal entries |

Opening a trade runs the Phase 6 risk engine as the final authority. If it does
not approve, the request returns `422 RISK_LIMIT_EXCEEDED` with the engine's
`violations[]` in `error.details` (e.g. `POSITION_SIZE_EXCEEDS_RISK`,
`MAX_POSITIONS`, `DAILY_LOSS_LIMIT`). When `size` is omitted the engine sizes the
position from the account's risk-per-trade. Closing computes gross P&L in minor
units, subtracts round-trip fees, and stores `r_multiple` against the initial risk.

### 15.8 Analytics

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/analytics` | P&L, win rate, profit factor, drawdown, expectancy, equity curve |

Returns summaries for `all`, `day`, `week` and `month`, an equity curve from
closed trades, and a per-strategy breakdown. A background task refreshes
`performance_metrics` snapshots when `ENABLE_BACKGROUND_TASKS=true`.

### 15.9 Data model

15 domain tables: `users`, `auth_sessions`, `account_settings`, `instruments`,
`market_snapshots`, `market_candles`, `watchlists`, `watchlist_items`,
`strategies`, `analysis_results`, `trade_signals`, `risk_assessments`,
`paper_trades`, `journal_entries`, `performance_metrics`, plus
`api_connections` and `notifications` for integration metadata and alerts.

UUID primary keys, foreign keys with `ON DELETE` behaviour, explicit indexes,
check constraints on enums and positive prices, UTC timestamps, and numeric
precision (`Numeric(24,10)` prices, `Numeric(30,10)` sizes, BIGINT minor units).

# System Architecture — AI Trading Intelligence Platform

| Field | Value |
| --- | --- |
| Document | Architecture v1.0 |
| Status | Awaiting approval — no implementation started |
| Companion docs | [PRD](./PRD.md) · [API & WebSocket spec](./API.md) |
| Baseline | Phase 0 market-data foundation is implemented and verified |

---

## 1. Architectural drivers

1. **Correctness over cleverness.** Money and risk maths are deterministic Python,
   unit-tested, and reproducible by hash. The LLM is never in the numeric path.
2. **Provenance everywhere.** Every number the operator sees can be traced to a
   provider response or a versioned derivation.
3. **Explicit failure.** No silent fallback to stale, synthetic, or partial data.
4. **Authority separation.** Risk limits are owned by the operator and enforced by
   a service that no other service (and no model) can write to.
5. **Asset-class ready, crypto first.** Instruments, quotes, and calendars are
   modelled generically so V2 equities/forex do not require a rewrite.
6. **Sandbox reality.** Preview exposes only the Next app; the engine runs on
   loopback behind a server-side proxy. Docker/Redis exist only in production.

---

## 2. Deployment topology

### 2.1 Current sandbox (development)

```
┌───────────────────────────────────────────────────────────────────────┐
│  Public preview host (HTTPS, cross-origin iframe)                     │
└───────────────────────────────┬───────────────────────────────────────┘
                                │  HTTPS
                    ┌───────────▼────────────┐
                    │  Next.js  :4000        │
                    │  • RSC pages           │
                    │  • /api/engine/[...]   │──┐ server-side only
                    │  • /ws proxy           │  │ x-engine-token
                    └───────────┬────────────┘  │
                                │               │
                    ┌───────────▼───────────────▼──────────┐
                    │  FastAPI engine  127.0.0.1:8000      │
                    │  routers → services → providers      │
                    └───────┬──────────────────┬───────────┘
                            │                  │
              ┌─────────────▼──────┐   ┌───────▼──────────────┐
              │ Postgres (Neon)    │   │ Coinbase / Kraken /  │
              │ data + cache +     │   │ FX (open.er-api) /   │
              │ audit              │   │ OpenRouter (LLM)     │
              └────────────────────┘   └──────────────────────┘
```

### 2.2 Production (Docker Compose)

```
Internet ──► Reverse proxy (Caddy/nginx, TLS, HSTS, rate limit)
                 │
     ┌───────────┴─────────────┐
     ▼                         ▼
 next :3000                api :8000  ──► worker (scheduler/scan/backtest)
     │                         │                 │
     └──────────┬──────────────┴────────┬────────┘
                ▼                       ▼
        Postgres (managed)          Redis (cache, pub/sub, queues)
                │
          object storage (optional: candle archives, backtest artifacts)
```

Compose services: `web`, `api`, `worker`, `postgres`, `redis`, `proxy`.
The engine is **not** published to the host; only the proxy is.

---

## 3. Service boundaries

| Service | Process | State | Sync/Async |
| --- | --- | --- | --- |
| Market Data | api (+ worker for refresh) | Postgres cache + candle store | sync request path, async refresh |
| Indicator Calc | in-process library | none (pure) | sync |
| Market Structure | in-process library | none (pure) | sync |
| Strategy Engine | in-process library | config from DB | sync |
| Signal Evaluation | in-process | none (pure) | sync |
| AI Explanation | api → OpenRouter | explanations table | async with timeout |
| Risk Engine | in-process | risk profile + daily state | sync, transactional |
| Paper Trading | api (+ worker monitor) | orders/fills/positions/ledger | sync + scheduled monitor |
| Analytics | api (SQL + Python) | reads trades/ledger | sync |
| Orchestrator | api (scan) / worker (backtest) | scans, backtest_runs | async jobs |

**Rule:** dependencies flow downward only —
`API → Orchestrator → {Strategy, Signal} → {Structure, Indicators} → MarketData`,
with `Risk` and `PaperTrading` reachable only from `Signal/API`, and `AI` reachable
only from `Signal/API` *after* numbers are frozen.

---

## 4. End-to-end data flows

### 4.1 Automatic scan

```
Scheduler/UI ──► Orchestrator.start_scan(universe, timeframes, config)
                   │  persist scan(status=running), emit scan.started
                   ├─► for each (symbol, tf) with bounded concurrency:
                   │     MarketData.get_candles ──► cache/provider/validate
                   │     Indicators.compute(closed candles)
                   │     Structure.detect(...)
                   │     Strategy.generate(...) ──► candidates[]
                   │     Signal.evaluate(candidates, quote, fx, costs)
                   │        ├─ gates: score, R:R, spread, net edge, session, cooldown
                   │        ├─ rank + dedupe ──► setup | no_trade
                   │        └─► Risk.assess(setup)  (size, limits, binding constraint)
                   │     persist setup + risk_assessment
                   │     emit scan.progress / setup.new
                   └─► persist scan(status=done, stats), emit scan.completed
                   └─► AI.explain(setup) async (non-blocking) ──► emit ai.ready
```

### 4.2 Manual analysis

`POST /analysis` → same pipeline for one symbol/timeframe, but **synchronous
through risk**, returning the full setup + assessment; AI explanation either
inline (if cached/cheap) or via `POST /setups/{id}/explain`.

### 4.3 Paper order lifecycle

```
setup.approved ──► PaperTrading.place_order(market|limit)
    → Risk.check_again (limits may have changed since setup)
    → fill model: price ± half_spread ± slippage, fee applied
    → ledger entries (fee, position open)
    → emit order.filled, position.opened
Monitor (each closed candle / tick):
    → mark price, unrealised P&L
    → TP1/TP2/TP3 partial closes, stop hit, trailing (V2)
    → close position, write trade, update daily_risk_state, emit position.closed
```

---

## 5. Market data pipeline

```
Provider adapter ──► Normaliser ──► Validator ──► Provenance ──► Cache ──► Store
   (Coinbase,           (canonical      (integrity     (live/        (PG     (candles,
    Kraken, FX)          candle/quote)    rules)        delayed)      TTL)     health)
```

### 5.1 Normalisation

- Canonical symbol `BASE-QUOTE` uppercase (`BTC-USD`); provider symbol mapping lives
  in `instruments.provider_map` (e.g. Kraken `BTC → XBT`).
- Canonical timeframe keys `1m,3m,5m,15m,1h`; `timeframe_seconds` is authoritative.
- All timestamps UTC, `timestamptz`. Prices `numeric(24,10)`, volume `numeric(30,10)`.

### 5.2 Validation rules (hard reject vs warning)

| Check | Severity | Action |
| --- | --- | --- |
| Non-finite or negative values | hard | drop candle |
| `high < max(open, close, low)` or `low > min(open, close, high)` | hard | drop candle |
| `open_time` in the future | hard | drop candle |
| Duplicate `open_time` | warning | keep last, count |
| Missing interval (gap) | warning | record `data_gaps`, surface in UI |
| Fewer candles than requested | warning | `partial_history` |
| Series older than SLA (5× interval, min 5m) | hard | fail over provider |
| Ticker crossed (`ask < bid`) | hard | fail over |
| Ticker older than 5 min | hard | fail over |
| FX older than 24h | warning → `delayed` | show staleness, block new entries if > 48h |

### 5.3 3-minute derivation (constraint C1)

Native 3m does not exist on either provider. Rule:

```
bucket_start = floor(open_time / 180) * 180
3m.open   = first 1m.open in bucket
3m.high   = max(1m.high)
3m.low    = min(1m.low)
3m.close  = last 1m.close
3m.volume = sum(1m.volume)
3m.is_final = all three 1m candles present AND final
```

Any bucket with a missing constituent is **omitted**, never partially aggregated.
`derived = true`, `derivation = "resample_1m"`, `source_timeframe_seconds = 60`.
Indicators on 3m require the same warmup discipline as native series.

### 5.4 Caching and freshness

| Layer | TTL | Notes |
| --- | --- | --- |
| Candle series | 20 s (config) | Key includes symbol, timeframe, limit |
| Ticker | 5 s | Half-spread must be fresh for cost modelling |
| FX | 15 min | Daily source; tag `as_of` |
| Provider health | 15 min validity | Older → `unknown` |
| Scan result | 60 s reuse window | Idempotency by config hash |

Postgres-backed TTL cache in dev; Redis in production behind the same `Cache`
interface (already abstracted in `backend/app/services/cache.py`).

### 5.5 Provider policy

- Order: Coinbase → Kraken. Both public, no API key for market data.
- Per-provider timeout 8 s, retry only on network errors (max 1), never on 4xx.
- Rate limiting: token bucket per provider; scan concurrency capped so combined
  request rate stays well under published limits.
- Failures recorded in `provider_health` and `data_quality_events`.

---

## 6. Technical analysis pipeline

### 6.1 Indicator library (decision: in-house, not TA-Lib/pandas-ta)

TA-Lib needs a C toolchain (absent here); pandas-ta has recurring version churn.
Both add build/runtime risk for a small, stable indicator set. Decision:
implement vectorised indicators in NumPy/Pandas with golden-value tests against
published reference data, pinned by `INDICATOR_SET_VERSION`.

MVP indicator set:

| Group | Indicators | Warmup (bars) |
| --- | --- | --- |
| Trend | EMA 9/21/50/200, VWAP (session), Supertrend(10,3) | 200 (EMA200) |
| Momentum | RSI 14, MACD 12/26/9, Stochastic 14/3 | 35 |
| Volatility | ATR 14, ATR percentile (100), Bollinger 20/2 | 100 |
| Volume | Volume SMA 20, volume z-score, OBV, relative volume | 20 |
| Structure | Swing highs/lows (fractal 2/2), S/R zones, range width | 20 |
| Context | Session (Asia/London/NY), spread bps, funding n/a (spot) | — |

Rules:
- Compute on **closed** candles only; the forming candle is shown but never used
  for signals (it is available to the UI for live feel, flagged `forming`).
- `min_bars` per indicator; insufficient → `{status: "insufficient_history"}`,
  never a fabricated 0.
- Every result carries `indicator_set_version` and the `as_of_candle` timestamp.

### 6.2 Market structure

Deterministic, index-referenced outputs:

| Output | Method |
| --- | --- |
| Swing points | Fractal with left/right = 2 bars, confirmed after right bars close |
| Trend state | Higher-highs/higher-lows vs lower-highs/lower-lows over last N swings |
| Break of structure (BOS) | Close beyond last confirmed swing in trend direction |
| Change of character (CHoCH) | Close beyond the counter-trend swing that started the leg |
| S/R zones | Clustered swing prices within 0.25×ATR, scored by touches and recency |
| Range vs expansion | Bollinger width percentile + ATR percentile |
| Liquidity sweep | Wick beyond swing then close back inside within 2 bars |

Each finding stores the candle indices that produced it so the AI and UI can
cite evidence rather than assert.

---

## 7. Strategy and signal pipeline

### 7.1 Strategy contract

```python
class Strategy(Protocol):
    key: str                  # "vwap_mean_reversion"
    version: str              # "1.0.0"
    timeframes: tuple[str, ...]
    required_regime: dict     # e.g. {"trend": "range", "volatility": "low"}
    def generate(self, ctx: AnalysisContext) -> list[Candidate]: ...
```

`Candidate` = direction, proposed entry, structural stop, target levels, evidence
list, per-strategy confidence, invalidation condition. **No size, no risk, no
account state.** Strategies are pure functions of the analysis context.

MVP strategies:

| Key | Idea | Regime | Typical hold |
| --- | --- | --- | --- |
| `vwap_mean_reversion` | Fade extension from session VWAP in a range | range, low-vol | 3–15 min |
| `ema_pullback` | Buy/sell pullback to EMA21 with trend alignment | trending | 5–30 min |
| `range_breakout_retest` | Break range, enter on retest with volume confirmation | compression→expansion | 10–60 min |
| `liquidity_sweep_reversal` | Sweep of swing liquidity, reversal close | any, needs sweep | 5–20 min |

### 7.2 Signal evaluation gates (all must pass)

| Gate | Rule | Reject reason code |
| --- | --- | --- |
| Warmup | All required indicators available | `INSUFFICIENT_HISTORY` |
| Direction consistency | Stop on correct side, targets monotonic | `MALFORMED_SETUP` |
| Spread | `spread_bps ≤ max_spread_bps` (default 5) | `SPREAD_TOO_WIDE` |
| Net edge | `expected_tp1_bps − costs_bps ≥ min_net_edge_bps` | `EDGE_BELOW_COSTS` |
| R:R | `rr1 ≥ min_rr` (default 1.2), `rr_final ≥ 2.0` preferred | `RR_TOO_LOW` |
| Volatility | ATR percentile within [20, 95] | `VOLATILITY_OUT_OF_BAND` |
| Session | Symbol/session allowed by config | `SESSION_FILTERED` |
| Cooldown | No new setup for symbol within N bars of last loss | `COOLDOWN_ACTIVE` |
| Data | `data_status` in {live, delayed} and not stale | `DATA_STALE` |
| Score | `score ≥ min_score` (default 65) | `SCORE_TOO_LOW` |

### 7.3 Scoring (0–100, deterministic)

| Component | Weight | Inputs |
| --- | --- | --- |
| Trend alignment | 20 | EMA stack, structure trend, HTF agreement |
| Structure quality | 20 | BOS/CHoCH clarity, S/R confluence, sweep presence |
| Momentum | 15 | RSI zone, MACD histogram slope, stochastic |
| Volume confirmation | 15 | relative volume, volume z-score at trigger |
| Volatility fit | 10 | ATR percentile vs target distance |
| Cost efficiency | 10 | net edge after costs relative to buffer |
| Data quality | 10 | gaps, partial history, provider latency, spread stability |

Score components are stored so the UI can explain the score and the AI can cite
it. Ties break deterministically by (score, net_edge, symbol).

### 7.4 Setup construction

- Entry: strategy-defined (limit at structure level) or market at next open.
- Stop: structural invalidation (swing ± 0.25×ATR buffer), never inside noise.
- Targets: TP1 = 1R or nearest opposing level, TP2 = 2R or next level,
  TP3 = 3R or range extreme; enforced monotonic.
- `expires_at`: entry valid for N bars (default 3) then `expired`.
- `data_snapshot_hash` = hash of (symbol, timeframe, first/last open_time, count,
  sha256 of closes) for reproducibility.

---

## 8. AI explanation pipeline

```
Setup (frozen) ──► Context builder ──► Schema-constrained prompt ──► OpenRouter
                        │                                              │
                        │                                    JSON parse + schema
                        │                                              │
                        ├── numeric cross-check ◄──────────────────────┘
                        │        (mismatch → reject)
                        ▼
              Explanation (llm | fallback) ──► persist ──► emit ai.ready
```

### 8.1 Context contract (input to the LLM)

Read-only JSON containing: symbol, timeframe, direction, entry, stop, targets,
R:R, size, risk amount in INR, score with components, indicator snapshot, structure
findings with candle indices, data provenance, cost breakdown, and the account's
limit *values* (never editable). No database IDs the model could act on, no keys,
no PII.

### 8.2 Output contract

```json
{
  "summary": "string, <= 240 chars",
  "thesis": "string, <= 1200 chars",
  "evidence": [{"claim": "string", "ref": "indicator|structure|cost", "value": "string"}],
  "risks": ["string"],
  "invalidation": "string",
  "confidence": "low|medium|high",
  "disclaimer": "string"
}
```

Rejected if: schema invalid, unknown keys, numeric fields present that contradict
the frozen context (tolerance 0), or text contains a guarantee/profit promise.

### 8.3 Guardrails

- No tools, no function calling, no retrieval, no write scope.
- Timeout 12 s; one retry on 5xx/rate-limit; then fallback.
- Fallback = deterministic template built from the same evidence (always available).
- Cache key `(setup_id, prompt_version)`; identical views do not re-bill.
- Daily token/cost budget in `llm_usage`; exceeding it forces fallback.
- Prompt-injection defence: market text (symbol names) is the only untrusted input,
  sanitised and length-capped; the model's output is never executed.

---

## 9. Risk management pipeline

**The risk engine is the only authority on size and limit compliance.**

```
Setup ──► Risk.assess(setup, account, risk_profile, daily_state, fx)
            1. validate setup invariants (stop present, sides correct)
            2. risk_per_unit = |entry − stop| (quote) × fx → account currency
            3. risk_amount = capital × risk_per_trade_bps
            4. raw_size = risk_amount / risk_per_unit
            5. apply caps in order, recording each binding constraint:
                 a. max notional (capital × max_leverage)
                 b. max symbol exposure
                 c. max concurrent positions
                 d. exchange min notional / step size
            6. reject if daily_loss_used + open_risk ≥ daily_limit
            7. reject if weekly_loss_used + open_risk ≥ weekly_limit
            8. reject if kill_switch
            9. return {approved, size, notional, risk_amount, binding_limit, reasons[]}
```

Invariants (property-tested):

- `size × |entry − stop| × fx ≤ risk_amount` always.
- `notional ≤ capital × max_leverage` always.
- No approval when daily/weekly loss limit is breached.
- No approval without a stop.
- Rejection always carries a machine-readable reason and a human explanation.

State: `daily_risk_state(account_id, trade_date)` updated transactionally on every
fill and close; realised P&L, fees, open risk, entry count, blocked flag.
Weekly state is derived by summing days (single source of truth, no drift).

Concurrency: assessment and order placement happen in one DB transaction with
`SELECT ... FOR UPDATE` on the account's daily row, preventing double-spend of the
same risk budget.

---

## 10. Paper trading architecture

### 10.1 State machines

```
Order:    new ──► partially_filled ──► filled
             └──► cancelled
             └──► rejected (risk/data/invalid)
Position: opening ──► open ──► partially_closed ──► closed
                        └──► closed (stop/target/manual/expired)
```

Illegal transitions raise and are audited; nothing is mutated in place.

### 10.2 Fill model

| Order type | Fill price | Fees | Slippage |
| --- | --- | --- | --- |
| Market | `ask + slippage` (buy) / `bid − slippage` (sell) | taker bps | configured bps |
| Limit | limit price if crossed; else pending | maker bps | 0 (with fill-probability caveat) |
| Stop exit | trigger price ± slippage (adverse) | taker bps | configured bps |

Half-spread is always paid (entry at ask, exit at bid for longs; inverse for shorts).
Every fill stores `fee`, `spread_cost`, `slippage_bps`, and `liquidity`.

### 10.3 Monitoring

Worker evaluates open positions on each closed candle (bar-based, documented) and,
when streaming is available, on ticker updates for stop protection. Mark price
carries its provenance; a stale mark never triggers a close — it raises
`DATA_STALE` and halts monitoring for that symbol with a visible warning.

### 10.4 Ledger

Append-only double-entry-lite: every economic event (deposit, open, fee, partial
close, final close, FX revaluation) writes a row with `balance_after` and an
`idempotency_key`. Balances are always recomputed from the ledger; a nightly
invariant job asserts `sum(entries) == balance`.

### 10.5 Reset and archival

Reset requires explicit confirmation, archives the account snapshot to
`paper_account_archive`, and starts a new ledger epoch. Nothing is deleted.

---

## 11. Performance analytics

Computed in SQL where possible, Python for trade-path metrics:

| Metric | Definition |
| --- | --- |
| Net P&L | Σ (exit − entry) × size × fx − fees − spread − slippage |
| Win rate | wins / closed trades |
| Profit factor | gross profit / gross loss |
| Expectancy (R) | mean realised R per trade |
| Payoff | avg win / avg loss |
| Max drawdown | peak-to-trough on the equity curve (realised + marked) |
| MAE / MFE | worst/best excursion per trade in R |
| Exposure time | time in market / total time |
| Breakdowns | strategy, timeframe, symbol, session, score bucket, direction |

Every response includes `sample_size` and a `statistical_warning` when n < 30.

---

## 12. Database schema

Money rule: **all monetary amounts are integer minor units** (paise/cents) plus an
ISO currency code. Prices are `numeric(24,10)`. Quantities `numeric(30,10)`.
All timestamps `timestamptz` UTC. No floats in persisted financial data.

### 12.1 Tables

| Table | Purpose | Key columns |
| --- | --- | --- |
| `users` | Operator identity | id, email, password_hash, status, created_at |
| `sessions` | Auth sessions | id, user_id, token_hash, expires_at, ip, user_agent |
| `accounts` | Trading account | id, user_id, name, base_currency, display_currency, capital_minor, created_at |
| `risk_profiles` | Versioned limits | id, account_id, version, risk_per_trade_bps, max_leverage_bps, daily_loss_limit_minor, weekly_loss_limit_minor, max_positions, max_symbol_positions, max_notional_minor, min_rr_bps, max_spread_bps, min_net_edge_bps, min_score, kill_switch, effective_from |
| `instruments` | Tradable symbols | symbol PK, base, quote, asset_class, provider_map jsonb, tick_size, step_size, min_notional, status |
| `universes` / `universe_members` | Scan sets | id, name, asset_class / universe_id, symbol, enabled |
| `candles` | OHLCV store | id, symbol, timeframe_seconds, provider, open_time, o/h/l/c/v, is_final, derived, derivation, source_timeframe_seconds, ingested_at, quality_flags |
| `fx_rates` | USD→INR etc. | id, base, quote, rate, provider, as_of, fetched_at, data_status |
| `indicator_snapshots` | Cached computations | id, symbol, timeframe_seconds, as_of_candle, indicator_set_version, payload jsonb |
| `structure_snapshots` | Cached structure | id, symbol, timeframe_seconds, as_of_candle, engine_version, payload jsonb |
| `strategy_configs` | Versioned params | id, strategy_key, version, params jsonb, enabled |
| `scans` | Scan runs | id, account_id, universe_id, timeframes, config_hash, engine_version, status, started_at, finished_at, stats jsonb, error |
| `scan_items` | Per symbol/tf result | id, scan_id, symbol, timeframe, status, candidate_count, decision, error |
| `setups` | Trade plans | id, account_id, scan_id, symbol, timeframe, strategy_key, direction, entry, stop_loss, tp1, tp2, tp3, rr1, rr2, rr3, score, score_components jsonb, evidence jsonb, net_edge_bps, est_cost_bps, data_status, data_snapshot_hash, engine_version, config_hash, status, expires_at, created_at |
| `ai_explanations` | Narration | id, setup_id, model, prompt_version, source, payload jsonb, validation_status, tokens_in, tokens_out, latency_ms, cost_minor, created_at |
| `risk_assessments` | Sizing decisions | id, setup_id, risk_profile_id, approved, binding_limit, requested_size, approved_size, notional_minor, risk_amount_minor, leverage_bps, reasons jsonb, created_at |
| `orders` | Paper orders | id, account_id, position_id, client_order_id UNIQUE, symbol, side, type, qty, limit_price, status, reject_reason, created_at, updated_at |
| `fills` | Executions | id, order_id, price, qty, fee_minor, fee_currency, spread_cost_minor, slippage_bps, liquidity, filled_at |
| `positions` | Open/closed exposure | id, account_id, symbol, direction, status, size, avg_entry, stop_loss, tp1..tp3, opened_at, closed_at, close_reason, setup_id, strategy_key, fx_entry |
| `trades` | Closed round trips | id, account_id, position_id, symbol, direction, opened_at, closed_at, entry_price, exit_price, size, gross_pnl_minor, fees_minor, net_pnl_minor, r_multiple, mae_r, mfe_r, fx_entry, fx_exit, exit_reason, engine_version |
| `ledger_entries` | Append-only money | id, account_id, ts, type, amount_minor, currency, ref_type, ref_id, balance_after_minor, idempotency_key UNIQUE |
| `daily_risk_state` | Limit tracking | account_id, trade_date PK, realised_pnl_minor, fees_minor, open_risk_minor, entries_count, blocked, updated_at |
| `journal_entries` | Operator notes | id, account_id, trade_id, setup_id, notes, tags text[], emotion, rule_adherence, created_at, updated_at |
| `backtest_runs` | Replays | id, account_id, strategy_config_id, symbols, timeframes, period_start, period_end, initial_capital_minor, cost_model jsonb, engine_version, data_snapshot_hash, status, metrics jsonb, created_at, finished_at |
| `backtest_trades` | Replay trades | id, run_id, symbol, direction, opened_at, closed_at, entry, exit, size, net_pnl_minor, r_multiple, exit_reason |
| `provider_health` | Provider status | (exists) provider, status, latency_ms, error, checked_at |
| `data_quality_events` | Integrity issues | (exists) provider, symbol, timeframe_seconds, severity, code, detail, created_at |
| `cache_entries` | TTL cache | (exists) key, payload jsonb, expires_at |
| `audit_log` | Actor trail | id, actor, action, entity, entity_id, before jsonb, after jsonb, ip, created_at |
| `llm_usage` | Budget | id, account_id, ts, model, tokens_in, tokens_out, cost_minor |

### 12.2 Entity relationships

```
users 1───n accounts 1───n risk_profiles (versioned)
  │                    │
  │                    ├──n scans 1───n scan_items
  │                    │        │
  │                    │        └──n setups 1───1 ai_explanations
  │                    │                   │
  │                    │                   └──n risk_assessments
  │                    │
  │                    ├──n orders 1───n fills
  │                    │      │
  │                    ├──n positions 1───1 trades
  │                    │      │              │
  │                    ├──n ledger_entries  └──n journal_entries
  │                    ├──n daily_risk_state
  │                    └──n backtest_runs 1───n backtest_trades

instruments 1───n candles
instruments 1───n universe_members n───1 universes
instruments 1───n setups / positions / trades (by symbol)
strategy_configs 1───n setups / backtest_runs
fx_rates (standalone, looked up by (base,quote) at time T)
provider_health / data_quality_events / cache_entries / audit_log / llm_usage
```

Key constraints:

- `candles` UNIQUE `(provider, symbol, timeframe_seconds, open_time)`;
  index `(symbol, timeframe_seconds, open_time)`.
- `orders.client_order_id` UNIQUE → idempotent retries.
- `ledger_entries.idempotency_key` UNIQUE → no double posting.
- `setups` CHECK `stop_loss <> entry`, targets ordered per direction.
- `trades` CHECK `net_pnl_minor = gross_pnl_minor - fees_minor`.
- `daily_risk_state` PK `(account_id, trade_date)`.
- FK delete behaviour: `RESTRICT` on financial records; `CASCADE` only for
  `universe_members`, `scan_items`, `backtest_trades`.

---

## 13. Technology choices

| Layer | Choice | Rationale / note |
| --- | --- | --- |
| Web | Next.js 16 (App Router), React 19, TypeScript strict | Existing; RSC keeps secrets server-side |
| UI | Tailwind v4, shadcn/ui, lucide | Existing component library, consistent dark theme |
| Charts | TradingView Lightweight Charts | Purpose-built for OHLCV + markers/overlays |
| State/data | Server Components + typed server client; TanStack Query for interactive islands | Avoids client-side secret handling |
| API | FastAPI + Pydantic v2 | Existing; typed contracts, async, OpenAPI |
| ORM/migrations | SQLAlchemy 2 async + Alembic | Existing; explicit, reviewable migrations |
| Analytics maths | NumPy + Pandas (in-house indicators) | Avoids TA-Lib C build and pandas-ta churn |
| DB | PostgreSQL (Neon in dev) | JSONB, numerics, transactional risk updates |
| Cache/queue (prod) | Redis | TTL cache, pub/sub for WS fan-out, job queue |
| AI | OpenRouter (model pinned per prompt version) | Single key, model swap without code change |
| Realtime | FastAPI WebSocket → Next `/ws` proxy | Preview only exposes port 4000 |
| Auth | Session cookie (httpOnly, SameSite=Lax) + Argon2id | Simple, no third-party dependency for one user |
| Testing | pytest, Hypothesis, respx, Playwright | Determinism + provider failure injection |
| Deploy | Docker Compose + Caddy | One-command prod; no Kubernetes overhead |
| Observability | structlog JSON logs, Prometheus metrics, Sentry | Request IDs, provider SLIs, error tracking |

---

## 14. External API requirements

| Provider | Purpose | Auth | Limits / notes | Failure handling |
| --- | --- | --- | --- | --- |
| Coinbase Exchange | Candles, ticker (USD pairs) | None (public) | 300 candles/request; 3m unsupported; ~10 req/s public | Fail over to Kraken; record health |
| Kraken | Candles, ticker (fallback) | None (public) | 720 rows; intervals 1/5/15/60…; 3m unsupported | Fail over; record health |
| open.er-api.com | USD→INR FX | None | Daily cadence; free tier | Mark `delayed`; block new entries if > 48 h stale |
| OpenRouter | Explanations | `LLM_API_KEY` (server only) | Budget-capped, 12 s timeout | Deterministic fallback; never blocks trading |
| (V2) NSE/BSE data | Equities | TBD vendor key | Separate PRD | — |
| (V2) US equities | Equities | TBD vendor key | Separate PRD | — |
| (V2) Forex | Compliant instruments | TBD vendor key | Regulatory review required | — |

Explicitly excluded: Binance (HTTP 451 from this host), any real-order endpoint,
any provider requiring credentials in the browser.

---

## 15. Security architecture

### 15.1 Zones and trust

```
[Browser]  untrusted — no secrets, no direct engine access
    │ HTTPS, session cookie
[Next server]  trusted boundary — holds ENGINE_API_TOKEN, proxies only
    │ loopback + x-engine-token
[FastAPI engine]  trusted — holds DB + LLM credentials
    │ TLS
[Postgres]  trusted, private network
```

### 15.2 Controls

| Control | Implementation |
| --- | --- |
| Secrets | `.env` server-side only; never in `NEXT_PUBLIC_*`; `.env` gitignored; `.env.example` documents names only |
| Engine auth | `x-engine-token` (constant-time compare), loopback bind, `/healthz` the only open probe |
| User auth | httpOnly + Secure + SameSite=Lax session cookie, Argon2id hashes, idle + absolute expiry |
| CSRF | SameSite cookie + `Origin` check on state-changing routes + double-submit token for forms |
| Authorization | Every account-scoped query filtered by `session.user_id`; no IDOR via path params |
| Input validation | Pydantic models, symbol regex, bounded numerics, enum-only status transitions |
| Rate limiting | Per-IP and per-session buckets at proxy + engine; stricter on auth and analysis |
| LLM isolation | No tools, no write path, schema-validated output, numeric cross-check, sanitised input, budget cap |
| Audit | `audit_log` on limit changes, orders, resets, auth events, kill switch |
| Least privilege | Separate DB roles: `app_rw`, `migrator`, `readonly_analytics` |
| Transport | TLS everywhere in prod; HSTS; secure cookies |
| Data protection | Encrypted managed Postgres; backups encrypted; no PII beyond operator email |
| Dependency hygiene | Lockfiles, `pip-audit`/`bun audit` in CI, pinned versions |
| Real-order prevention | No broker SDK installed, no execution credentials, `execution_mode` asserted `paper` at startup |

### 15.3 Threat notes

- **Prompt injection** via symbol/asset names: input sanitised, model output never
  executed, numbers cross-checked.
- **Risk-budget race** (two concurrent orders): row lock on `daily_risk_state`.
- **Replay/duplicate orders**: `client_order_id` and ledger `idempotency_key`.
- **Stale data used as fresh**: provenance + SLA gates block entries, never "assume".
- **Secret leakage in logs**: structured logging filters token/API-key fields.

---

## 16. Testing requirements

| Level | Scope | Tools | Gate |
| --- | --- | --- | --- |
| Unit | Indicators vs golden values; scoring; cost maths; sizing | pytest | 100% of indicator set has reference tests |
| Property | Risk invariants, target ordering, ledger sum, no-lookahead | Hypothesis | 10k cases per property, zero failures |
| Contract | Pydantic/JSON schema ↔ TS types; API response shapes | pytest + typecheck | Schema drift fails CI |
| Integration | Providers (respx fixtures), cache, DB transactions | pytest + Postgres | Runs against real Postgres, rollback per test |
| Pipeline | Scan end-to-end with recorded fixtures → setup or no_trade | pytest | Deterministic snapshot per scenario |
| Backtest | Same code path as paper; reproducibility by hash | pytest | Two runs → identical trade list |
| Failure injection | Provider down/stale/garbage, LLM down, DB blip | pytest + respx | Explicit error states, no substitution |
| Security | Authz matrix, token missing, IDOR, CSRF | pytest + Playwright | No cross-account access |
| E2E | Scan → setup → paper order → close → analytics | Playwright | Core loop green in CI |
| Load | 50 symbols × 5 timeframes scan; 20 concurrent WS clients | k6/locust | p95 targets from PRD §5 |
| Migration | Upgrade from empty + from previous head; downgrade | Alembic in CI | Idempotent, reversible |

Current baseline: 20 backend tests green, `tsc --noEmit` clean, live and offline
paths verified manually.

---

## 17. Deployment architecture

### 17.1 Development (this sandbox)

- `bun run backend` → uvicorn on `127.0.0.1:8000` (factory, token-gated).
- `bun run dev` → Next on `:4000`; BFF proxies `/api/engine/*`.
- `bun run backend:migrate` → Alembic.
- `bun run backend:test` → pytest.
- No Docker/Redis; Postgres-backed cache.

### 17.2 Production

```
proxy (Caddy, TLS, HSTS, rate limit)
 ├── web      :3000   Next standalone build
 ├── api      :8000   uvicorn, 2–4 workers, internal network only
 ├── worker   :—      scheduler (candle refresh, position monitor), job runner
 ├── postgres :5432   managed (Neon/RDS), daily PITR backups
 └── redis    :6379   cache + pub/sub + queue
```

Deployment steps: build images → run migrations as a one-shot job → start api →
start worker → start web → health-gate via `/api/v1/health` → smoke test.

Operational requirements:
- Backups: daily full + PITR; quarterly restore drill.
- Metrics: request latency, provider error rate, scan duration, open positions,
  risk blocks, LLM spend.
- Alerts: engine down, provider down > 5 min, stale data > 2× SLA, daily loss
  limit hit, LLM budget exhausted.
- Rollback: previous image tag + forward-only migrations (no destructive downgrade
  in prod; expand/contract pattern).
- Runbook: restart engine, rotate engine token, rotate LLM key, reset paper account,
  re-run migrations, restore backup.

### 17.3 Environments

| Env | Data | LLM | Purpose |
| --- | --- | --- | --- |
| local | Neon dev DB | optional | development |
| staging | separate DB, real market data | capped | pre-release checks |
| prod | managed DB, real market data | budget-capped | personal use |

---

## 18. Repository layout (target)

```
backend/
  app/
    api/routes/        market, analysis, scans, setups, risk, paper, journal,
                       analytics, backtests, system
    services/
      market_data.py   (done)
      cache.py         (done)
      indicators/      pure indicator library + versions
      structure/       swing/BOS/CHoCH/zones
      strategies/      one module per strategy
      signal_eval.py   gates, scoring, ranking
      risk.py          authoritative sizing + limits
      paper/           broker, fills, ledger, monitor
      analytics.py     metrics
      backtest.py      replay
      ai/              context builder, client, validator, fallback
      scanner.py       orchestrator
    models.py          SQLAlchemy (extend)
    schemas.py         Pydantic (extend)
  migrations/
  tests/               unit, property, integration, fixtures
src/
  app/                 pages + route handlers (BFF)
  components/          ui + domain components
  lib/engine/          typed server client + shared types
docs/                  PRD, ARCHITECTURE, API
```

---

## 19. Architecture decisions and trade-offs

| # | Decision | Alternative rejected | Why |
| --- | --- | --- | --- |
| A1 | Python owns all numbers; LLM narrates | LLM computes setups | Determinism, auditability, safety |
| A2 | USD pairs + FX conversion | INR-native pairs | INR book is ~113 bps wide and near-illiquid |
| A3 | 3m derived from 1m | Drop 3m timeframe | Requirement kept; derivation is exact and labelled |
| A4 | In-house indicators | TA-Lib / pandas-ta | No C toolchain; stable, testable, pinned |
| A5 | Postgres TTL cache in dev, Redis in prod | Redis everywhere | Redis absent in sandbox; interface keeps parity |
| A6 | Next BFF instead of exposing FastAPI | Publish port 8000 | Only 4000 is previewable; hides engine + keys |
| A7 | Bar-close monitoring for paper stops | Tick-perfect stops | Reproducible and matches backtests; documented limitation |
| A8 | Integer minor units for money | Floats/Decimals everywhere | No rounding drift; exact ledger reconciliation |
| A9 | Versioned risk profiles | Mutable single row | Auditability of limit changes |
| A10 | Explicit NO TRADE | Always return best candidate | Honesty; avoids forcing trades below cost |

---

## 20. Known limitations accepted at design time

1. Paper stops are evaluated on candle close, not tick-by-tick, in the MVP.
2. FX is daily-cadence; intraday INR P&L is an approximation by design and labelled.
3. Fee drag (constraint C5) means many scans legitimately return NO TRADE.
4. No multi-user isolation until authentication lands (Phase 5).
5. Backtest fills assume next-open execution with fixed slippage; no order-book
   simulation.
6. Shorts are paper-only with no borrow/margin modelling.
7. Redis/Docker are production-only; dev parity is behavioural, not infrastructural.

---

## 21. Phase 5 — technical analysis and scalping strategy engine

A deterministic, dependency-free Python layer that turns verified OHLCV bars into
screened scalping setups. It lives beside the Phase 3 engine (`app/analysis/`)
and shares its `Bar` primitive; nothing in this layer performs I/O, uses the LLM,
or sees future candles.

### 21.1 Modules

| Module | Responsibility |
| --- | --- |
| `analysis/indicators.py` | EMA 9/20/21/50, RSI 14, MACD, VWAP (cumulative + rolling), ATR 14 / ATR%, Bollinger, ADX with ±DI, volume MA, Stochastic RSI. All causal, `None` during warm-up. |
| `analysis/structure.py` | Confirmed swing highs/lows, HH/HL/LH/LL, support/resistance clusters, BOS, CHoCH, consolidation, breakout, retest, liquidity sweep, candlestick patterns. |
| `analysis/setup_scoring.py` | Fixed 0–100 weighted screen (see 21.4). |
| `analysis/strategies.py` | Strategy A (EMA + VWAP trend), B (breakout + retest), C (S/R reversal), hard pre-filters, structured output. |
| `analysis/mtf.py` | Multi-timeframe alignment across 1h/15m/5m/3m/1m. |

### 21.2 No-look-ahead guarantee

A swing pivot at index `i` is only reported once `right` bars have printed after
it. Every indicator is a function of inputs `0..i` only. Tests assert *prefix
invariance*: the value at bar `t` computed on the full series equals the value
computed on `bars[:t+1]`, and the swing set on a prefix equals the subset of the
full swing set confirmed by `t`. Appending future bars cannot change a past
decision.

### 21.3 Strategy definitions

* **A — EMA + VWAP trend following.** Requires a stacked EMA 9/21/50 trend,
  EMA separation ≥ 0.1 ATR, price on the correct side of VWAP, MACD histogram
  aligned, relative volume ≥ 1.0×, and a pullback into the EMA 21 zone. Stop is
  the farther of the last swing and EMA 50, buffered 0.25 ATR.
* **B — Breakout and retest.** Measures a tight range (≤ 2.5 ATR wide) on the
  bars *before* the breakout bar, requires a confirmed close outside the range
  and a retest that holds within 0.5 ATR. Stop is 0.5 ATR beyond the broken
  level. Signals only after the retest — otherwise `AWAITING_RETEST`.
* **C — Support/resistance reversal.** Requires a confirmed level with ≥ 2
  touches, a rejection candle at it, RSI turning with the reversal, and a stop
  within 2 ATR of entry (else `STOP_TOO_WIDE`, because it is no longer a scalp).

Every strategy returns `signal` or `no_trade` with explicit reason codes. There
is no code path that emits a trade without a stop on the correct side.

### 21.4 Scoring (screening only, not win probability)

| Component | Max |
| --- | --- |
| Trend alignment | 20 |
| Market structure | 20 |
| Entry confirmation | 20 |
| Volume | 15 |
| Momentum | 10 |
| Risk-to-reward | 15 |
| **Total** | **100** |

### 21.5 Hard filters

Applied before any strategy runs: insufficient bars, spread above the cap,
volatility outside the ATR% band, and average dollar volume below the liquidity
floor. A failure blocks all three strategies with the same reasons — the engine
never silently drops a candidate.

### 21.6 Multi-timeframe gating

1h is context, 15m is bias, 5m forms the setup, 3m and 1m confirm entry. 1h and
15m must agree; alignment is weighted (30/25/20/15/10) and must clear the
configured minimum. Missing timeframes produce `MISSING_TIMEFRAME` rather than
invented context.

### 21.7 Validation

* 46 Phase 5 unit tests cover indicators, structure, scoring, strategies, MTF and
  walk-forward integrity (150 backend tests total).
* A live walk-forward replay over 600 real 5m BTCUSDT candles produced 19 signals
  across 543 evaluations (3.5%) with all stop/target/score invariants holding —
  the engine does not force trades.

---

## 22. Phase 6 — Risk & money-management engine

### 22.1 Authority

`app/analysis/risk_engine.py` is a pure, deterministic module with no database,
network or LLM access. It is the **final authority** before a paper trade opens:
`PaperService.open()` builds the engine inputs, calls `evaluate()`, and refuses to
persist the trade unless `plan.approved` is true. A rejection surfaces as
`422 RISK_LIMIT_EXCEEDED` with the engine's `violations[]` attached.

All money arithmetic uses `Decimal` (context precision 28). Floats are accepted
only at the API boundary and converted through their shortest `repr`, so no binary
rounding artefact reaches the authoritative maths.

### 22.2 Inputs

* `InstrumentSpec` — tick size, quantity precision, lot size, contract multiplier,
  min quantity/notional, max leverage, margin rate, maker/taker fee bps, slippage
  bps. Unknown/invalid specs are rejected with `MISSING_CONTRACT_INFO`.
* `AccountRiskConfig` — capital, currency, risk %, daily/weekly loss %, max open
  positions, max portfolio exposure %, max consecutive losses, min R:R, max
  spread, quote→account FX, kill switch.
* `AccountState` — open positions/notional, realised P&L today/week, consecutive
  losses, derived from paper trades by `app/services/risk_inputs.py`.
* `MarketLevels` — swing high/low, ATR, strategy invalidation, support/resistance.

### 22.3 Sizing

`risk_per_unit = |entry − stop| × multiplier × fx + entry/exit fees + slippage +
spread`. `size = risk_amount / risk_per_unit`, then rounded **down** to the lot
size and quantity precision, so `max_loss ≤ risk_amount` always. Notional, margin,
leverage and the portfolio-exposure cap are computed in the account currency.

### 22.4 Stops and targets

* `structure_stop()` places the stop beyond the structural references (lowest of
  swing low / invalidation / support minus an ATR buffer for longs; mirrored for
  shorts). It never consults R:R, so a stop is never moved to manufacture reward.
* `take_profits()` prefers real levels (resistance/swing high for longs, support/
  swing low for shorts), requiring ≥1R/1.5R/2.5R respectively, then falls back to
  1.5R/2.5R/4R. Targets are aligned to tick and forced monotonic.
* Partial splits 50/30/20, break-even at +1R, and an ATR trailing-stop rule are
  emitted with every plan.

### 22.5 Rejection gates

`STOP_MISSING`, `STOP_WRONG_SIDE`, `INVALID_PRICE`, `PRICE_NOT_ON_TICK`,
`POSITION_SIZE_EXCEEDS_RISK`, `MIN_LOT_VIOLATION`, `MIN_NOTIONAL_VIOLATION`,
`DAILY_LOSS_LIMIT`, `WEEKLY_LOSS_LIMIT`, `MAX_POSITIONS`,
`MAX_CONSECUTIVE_LOSSES`, `PORTFOLIO_EXPOSURE`, `INSUFFICIENT_MARGIN`,
`STALE_DATA`, `SPREAD_TOO_WIDE`, `RR_BELOW_MIN`, `MISSING_CONTRACT_INFO`,
`KILL_SWITCH`. Gates accumulate rather than short-circuit, so the operator sees
every reason.

### 22.6 Integration

* `POST /risk/evaluate` returns the full `TradePlan` (entry, stop, TP1–3, sizing,
  fees, slippage, max loss, potential profit, R:R, margin, leverage, trailing,
  break-even, `validation_status`, `violations`).
* `POST /risk/position-size`, `POST /risk/validate` and `GET /risk/exposure`
  remain available unchanged.
* New account columns `max_portfolio_exposure_pct` and `max_consecutive_losses`
  (migration `0004_risk_engine_fields`).

### 22.7 Validation

* 45 isolated unit tests (`tests/test_risk_engine.py`) cover sizing with
  multipliers/lots/precision, fee/slippage/spread inclusion, structure and ATR
  stops, structural and fallback targets, every rejection code, explicit-size
  validation, risk-basis selection and Decimal determinism.
* 5 endpoint tests cover approved plans, structural stop derivation, missing
  stop, low R:R and oversized positions.
* Full suite: **200 backend tests pass**; frontend typecheck clean.
* Live check against the running engine: a structural BTC-USD long returned an
  approved plan (auto-sized, `max_loss ≤ risk_amount`); an oversized size was
  rejected with `POSITION_SIZE_EXCEEDS_RISK` + margin/exposure reasons; a low-R:R
  setup was rejected with `RR_BELOW_MIN`; a paper trade without a stop was
  refused. No trade opened without an approved engine plan.

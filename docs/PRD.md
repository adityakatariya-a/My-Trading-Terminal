# Product Requirements Document — AI Trading Intelligence Platform

| Field | Value |
| --- | --- |
| Document | PRD v1.0 |
| Status | Awaiting approval — no implementation started |
| Scope | Phase 1 design (crypto scalping MVP, paper trading only) |
| Owner | Personal use, single operator |
| Last verified against code | Phase 0 market-data foundation (`backend/`, commit `ab7caa9` + working tree) |

---

## 1. Vision

A professional-grade, personal trading **research** platform that scans cryptocurrency
markets, finds scalping opportunities, produces fully-specified trade setups
(entry, stop, three targets, size, R:R, score, reasoning), enforces the operator's
risk limits without exception, and lets the operator rehearse execution through
paper trading with honest cost modelling and performance analytics.

The platform is explicitly **not** an auto-trader and **not** a signal-selling
service. In the MVP it never places a real order, never promises profit, and
never invents a number.

### 1.1 Product principles (binding, testable)

| # | Principle | How it is enforced |
| --- | --- | --- |
| P1 | No fabricated market data | Single provenance enum on every payload; no mock code path exists |
| P2 | No trade without a stop loss | `Setup` schema requires `stop_loss`; risk engine rejects otherwise |
| P3 | Deterministic numbers, AI narrates only | All prices, sizes, scores computed in Python; LLM output is text-only and schema-validated |
| P4 | Risk limits are authoritative and user-owned | Limits stored server-side; LLM has no write path to them |
| P5 | NO TRADE is a valid, first-class output | Every scan/analysis returns `decision: "no_trade"` with reasons |
| P6 | Paper by default, real execution absent | `execution_mode` is a constant `"paper"` in MVP; no broker credentials exist |
| P7 | Costs are always modelled | Fees + spread + slippage applied to every fill and every backtest |
| P8 | Data class is always visible | `live / delayed / historical / unavailable` shown in UI, never hidden |
| P9 | Reproducibility | Every setup and backtest stores engine version, data snapshot hash, config hash |
| P10 | Fail visibly | Provider/engine/AI outages produce explicit error states, never silent fallbacks to stale or synthetic values |

---

## 2. Users and jobs to be done

**Primary persona — the operator (single user, self-hosted).**

| Job | Trigger | Desired outcome |
| --- | --- | --- |
| Scan the market for scalps | Start of a trading session | Ranked shortlist of qualified setups, or an explicit "nothing qualifies" |
| Deep-dive one asset | Noticing a symbol | Full technical read + a trade plan with defined risk |
| Understand *why* | Reviewing a setup | Plain-language rationale tied to concrete indicator evidence |
| Size a position safely | Before taking a trade | Position size that risks exactly the configured % and respects daily/weekly limits |
| Rehearse | Testing an idea | Paper position with realistic fills, fees, and P&L |
| Learn from results | Weekly review | Expectancy, win rate, R-distribution, drawdown, per-strategy breakdown |
| Validate a strategy | Before trusting it | Backtest over historical candles with the same cost model |

Non-goals for the MVP: social features, copy trading, multi-tenant SaaS billing,
real-money execution, mobile apps, derivatives/leverage trading, portfolio
optimisation across asset classes.

---

## 3. Scope

### 3.1 In scope (MVP)

- Crypto spot scalping on **USD-quoted** pairs; account denominated in **INR**.
- Timeframes **1m, 3m, 5m, 15m, 1h**.
- Automatic scanning of a configurable universe + manual single-asset analysis.
- Long **and** short setups (paper shorts allowed; live shorting out of scope).
- Entry, stop loss, three take-profits, position size, R:R, quality score, reasoning.
- AI narration with deterministic fallback.
- Risk engine with capital, per-trade risk %, daily and weekly loss limits.
- Paper trading with fees, spread, slippage, partial TPs.
- Journal + performance analytics.
- Historical backtesting on stored candles.
- Live UI updates over WebSocket.

### 3.2 Out of scope (MVP) / deferred

| Item | Version |
| --- | --- |
| Real-money order execution | Not planned until V3, and only behind an explicit separate approval |
| Indian equities (NSE/BSE) | V2 |
| US equities | V2 |
| Compliant forex instruments | V2 |
| Options, futures, perpetuals | V3 candidate |
| Multi-user accounts, teams, billing | V3 candidate |
| Mobile native apps | V3 candidate |

### 3.3 Verified platform constraints (measured, not assumed)

These were measured in this environment during Phase 0. They directly shape the
architecture and must not be re-litigated later without new evidence.

| # | Constraint | Evidence | Architectural consequence |
| --- | --- | --- | --- |
| C1 | **No native 3-minute candles** on either provider | Coinbase `granularity=180` → `400 Unsupported granularity`; Kraken `interval=3` → `EGeneral:Invalid arguments` | 3m is **derived** by deterministic resample of closed 1m candles; must be labelled `derived` |
| C2 | **INR-quoted pairs are unusable for scalping** | `BTC-INR` spread ≈ **113 bps**, 24h volume ≈ 0.05 BTC, sparse 1m candles (10-minute gaps); `BTC-USD` spread ≈ **0.0017 bps** | Analyse USD pairs; convert to INR at the FX layer. Never trade the illiquid INR book |
| C3 | **Binance blocked** from this host | HTTP 451 | Providers: Coinbase primary, Kraken fallback (already implemented) |
| C4 | **No Docker, no Redis** in this sandbox | `docker: command not found`, `redis-server: command not found` | Dev runs as local processes with Postgres-backed TTL cache; Redis + Compose are production-only |
| C5 | **Fee drag dominates a scalp** | Coinbase taker ≈ 60 bps → ~120 bps round trip; Kraken taker ≈ 26 bps → ~52 bps round trip | Minimum net-edge gate; fee model configurable per venue; see §9.4 |
| C6 | **FX source available but daily-cadence** | `open.er-api.com` returns INR 92.9446, updated 00:02 UTC | FX tagged with its own provenance + staleness rule; trades lock the entry FX rate |
| C7 | Only port 4000 is preview-reachable | Preview is an iframe to the Next app | Engine stays on loopback; Next acts as BFF; WebSockets proxied through Next |

---

## 4. Functional requirements

Requirement IDs are stable and referenced by acceptance criteria (§12) and tests.

### 4.1 Account & risk configuration (ACC / RSK)

| ID | Requirement |
| --- | --- |
| ACC-1 | Operator sets trading capital; default currency INR; base unit paise-safe (store minor units). |
| ACC-2 | Account currency INR by default; USD supported; display currency selectable without changing accounting currency. |
| ACC-3 | Capital, risk %, and limits are editable; every change is versioned and audit-logged with old/new values. |
| ACC-4 | A change to limits takes effect for new evaluations immediately and never retroactively alters open positions. |
| RSK-1 | Per-trade risk % configurable (default 0.5%, hard cap 2.0% enforced by server). |
| RSK-2 | Daily loss limit configurable as % of capital or absolute INR (default 2%). |
| RSK-3 | Weekly loss limit configurable (default 5%). |
| RSK-4 | Max concurrent positions, max notional exposure, max leverage, max positions per symbol are configurable. |
| RSK-5 | Limits can only be edited by the authenticated operator, never by AI, strategy, or scan code. |
| RSK-6 | A "kill switch" blocks all new paper entries until explicitly re-enabled. |

### 4.2 Market data (MKT)

| ID | Requirement |
| --- | --- |
| MKT-1 | Fetch OHLCV for 1m/5m/15m/1h natively from Coinbase, Kraken as fallback. |
| MKT-2 | Derive 3m by resampling closed 1m candles; label `derived: true`, `derivation: "resample_1m"`. |
| MKT-3 | Validate every candle (finite, OHLC-consistent, non-negative volume, no future timestamps, de-duplicated). |
| MKT-4 | Reject stale series (per-timeframe SLA) and fail over to the next provider. |
| MKT-5 | Persist candles for history/backtesting; expose gap/partial-history warnings. |
| MKT-6 | Provide bid/ask/last with spread in absolute and bps; never a mid-only price. |
| MKT-7 | Provide USD→INR FX with its own provenance, timestamp, and staleness rule. |
| MKT-8 | If no provider yields valid data: HTTP 503 + `data_status: "unavailable"`; UI renders nothing. |
| MKT-9 | Every payload carries `provider`, `data_status`, `fetched_at`, `cached`, `warnings[]`. |

### 4.3 Technical analysis (TA)

| ID | Requirement |
| --- | --- |
| TA-1 | Compute indicators deterministically from closed candles only (no lookahead, no repainting). |
| TA-2 | Minimum history per indicator declared; insufficient history → indicator omitted with reason, never zero-filled. |
| TA-3 | Indicator set is versioned; results store the version used. |
| TA-4 | Market structure: swing points, trend state, break of structure, change of character, support/resistance zones, range/expansion, liquidity sweep. |
| TA-5 | Structure output is explainable: each finding references candle indices. |
| TA-6 | Volatility regime (ATR percentile) and session context computed for gating. |

### 4.4 Strategies & signal evaluation (STR / SIG)

| ID | Requirement |
| --- | --- |
| STR-1 | Strategies are pluggable modules with declared params, timeframe support, regime requirements. |
| STR-2 | MVP strategy set: VWAP mean-reversion, EMA pullback continuation, range breakout-retest, liquidity-sweep reversal. |
| STR-3 | A strategy emits *candidates* with evidence; it may not size positions or set risk. |
| SIG-1 | Candidates pass gates: min score, min R:R, max spread, volatility bounds, session filter, cooldown, net-edge-after-costs. |
| SIG-2 | Competing candidates are de-duplicated and ranked; conflicts are reported, not silently resolved. |
| SIG-3 | Output is exactly one of `long_setup`, `short_setup`, or `no_trade` with machine-readable reasons. |
| SIG-4 | Setup contains entry, stop, TP1/TP2/TP3, R:R per target, score 0–100 with component breakdown. |
| SIG-5 | Targets are ordered monotonically and consistent with direction; stop is on the correct side of entry. |

### 4.5 AI explanation (AI)

| ID | Requirement |
| --- | --- |
| AI-1 | LLM receives a frozen, validated JSON context; it returns narrative fields only. |
| AI-2 | Any numeric field echoed by the LLM is cross-checked against the deterministic input; mismatch → output rejected. |
| AI-3 | AI output is schema-validated; invalid output → deterministic template fallback. |
| AI-4 | AI failure never blocks a setup, a risk decision, or a paper fill. |
| AI-5 | Every explanation records model, prompt version, token usage, latency, and whether it was LLM or fallback. |
| AI-6 | AI has no tool access, no database write access, and no ability to change limits, size, entry, stop, or targets. |
| AI-7 | Explanations are cached by `(setup_id, prompt_version)`; repeated views do not re-bill. |
| AI-8 | No guarantees, no price predictions beyond the setup's own levels; disclaimers are part of the contract. |

### 4.6 Scanning (SCN)

| ID | Requirement |
| --- | --- |
| SCN-1 | Universe is configurable (default: liquid USD majors). |
| SCN-2 | Scan runs over universe × selected timeframes with bounded concurrency and provider rate-limit awareness. |
| SCN-3 | Progress streams over WebSocket (`scan.progress`) with counts and per-symbol status. |
| SCN-4 | A scan is cancellable; partial results are retained and labelled partial. |
| SCN-5 | Each scan stores engine version, config hash, universe, timeframes, started/finished timestamps. |
| SCN-6 | Scans are idempotent per (universe, timeframe, config) within a short window; repeat triggers reuse a fresh result. |
| SCN-7 | A scan that finds nothing returns `no_trade` with reasons per symbol (not an error). |

### 4.7 Paper trading (PAP)

| ID | Requirement |
| --- | --- |
| PAP-1 | Orders are simulated: market (taker), limit (maker), with explicit slippage and fee model. |
| PAP-2 | Entry fills include half-spread + slippage; exits likewise; all costs recorded per fill. |
| PAP-3 | Partial take-profits: configurable split across TP1/TP2/TP3 (default 50/30/20). |
| PAP-4 | Stop and targets monitored on candle close for bar-based strategies (documented behaviour). |
| PAP-5 | Position state machine is enforced; illegal transitions rejected. |
| PAP-6 | Ledger is append-only and reconcilable: balances derive from ledger entries. |
| PAP-7 | Unrealised P&L uses latest verified mark price with its provenance attached. |
| PAP-8 | Paper account can be reset only with explicit confirmation; history is archived, not deleted. |
| PAP-9 | Shorts allowed in paper with symmetric cost model. |
| PAP-10 | No code path can emit a real order; enforced by absence of broker client and a constant execution mode. |

### 4.8 Journal & analytics (JRN / ANL)

| ID | Requirement |
| --- | --- |
| JRN-1 | Every closed trade can be annotated: tags, emotion, rule adherence, notes. |
| JRN-2 | Journal entries link to trade, setup, and originating scan. |
| ANL-1 | Metrics: net P&L, win rate, profit factor, expectancy (R), avg win/loss, payoff, max drawdown, Sharpe-like ratio, exposure time. |
| ANL-2 | Breakdown by strategy, timeframe, symbol, session, and score bucket. |
| ANL-3 | R-multiple distribution and MAE/MFE per trade. |
| ANL-4 | Analytics state the sample size and warn when it is statistically weak (n < 30). |

### 4.9 Backtesting (BT)

| ID | Requirement |
| --- | --- |
| BT-1 | Backtest replays stored candles through the *same* strategy + risk + cost code as live paper trading. |
| BT-2 | Bar-based fill assumption: decisions on close, fills at next open, with slippage; documented and not optimised away. |
| BT-3 | Results include equity curve, trade list, metrics, and the data snapshot hash. |
| BT-4 | No survivorship/lookahead: only candles with `open_time <= decision time` are visible. |
| BT-5 | Backtests are cancellable and bounded in runtime. |

---

## 5. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Latency | Single-asset analysis p95 ≤ 1.5 s (excluding LLM); scan of 8 symbols × 3 timeframes p95 ≤ 20 s |
| Freshness | 1m series must be ≤ 2 intervals old to be `live`; ticker ≤ 60 s |
| Determinism | Same candles + same config + same engine version → byte-identical numeric output |
| Availability | Engine failure degrades the UI to explicit error states; no silent data substitution |
| Auditability | Every limit change, order, fill, setup, and AI call is logged with actor and timestamp |
| Cost control | LLM spend capped per day; cached explanations; hard budget guard |
| Security | Secrets server-side only; engine on loopback; token-gated; no PII beyond operator |
| Accessibility | Keyboard-navigable tables/forms; WCAG AA contrast in dark theme |
| Observability | Structured JSON logs with request IDs; provider latency/error metrics; data-quality events |
| Data retention | Candles retained indefinitely (compressed); events 90 days; audit log permanent |

---

## 6. Module map

Nine backend services with explicit, one-directional dependencies. A module may
only call modules to its right/below, preventing circular logic and keeping the
LLM at the edge.

```
                     ┌──────────────────────────────────────────┐
   HTTP / WS  ──────►│  API Gateway (FastAPI routers, auth,     │
                     │  validation, rate limits)                │
                     └───────┬──────────────────────────────────┘
                             │
        ┌────────────────────┼────────────────────┬───────────────────┐
        ▼                    ▼                    ▼                   ▼
 ┌─────────────┐     ┌──────────────┐     ┌──────────────┐    ┌──────────────┐
 │ Orchestrator│     │ Risk Engine  │     │Paper Trading │    │  Analytics   │
 │ (scan/run)  │     │ (authority)  │     │   Engine     │    │   Service    │
 └──────┬──────┘     └──────▲───────┘     └──────┬───────┘    └──────▲───────┘
        │                   │                    │                   │
        ▼                   │                    ▼                   │
 ┌──────────────┐    ┌──────┴───────┐     ┌──────────────┐           │
 │   Strategy   │───►│   Signal     │     │   Ledger /   │───────────┘
 │    Engine    │    │  Evaluation  │     │   Positions  │
 └──────▲───────┘    └──────┬───────┘     └──────▲───────┘
        │                   │                    │
 ┌──────┴───────┐    ┌──────┴───────┐     ┌──────┴───────┐
 │   Market     │    │     AI       │     │   Market     │
 │  Structure   │    │ Explanation  │     │    Data      │
 └──────▲───────┘    └──────▲───────┘     └──────▲───────┘
        │                   │                    │
 ┌──────┴───────────────────┴────────────────────┴───────┐
 │              Indicator Calculation Service             │
 └──────────────────────────▲─────────────────────────────┘
                            │
                 ┌──────────┴───────────┐
                 │  Market Data Service │──► Coinbase / Kraken / FX
                 └──────────────────────┘
```

### 6.1 Module responsibilities

| # | Module | Responsibility | Must never |
| --- | --- | --- | --- |
| M1 | **Market Data Service** | Provider adapters, failover, validation, provenance, caching, persistence, FX rates | Invent data; return partial series silently; serve mock prices |
| M2 | **Indicator Calculation Service** | Pure functions over closed candles; versioned indicator set; warmup handling | Peek at future candles; zero-fill missing history |
| M3 | **Market Structure Service** | Swings, BOS/CHoCH, trend, S/R zones, ranges, sweeps | Assign trade direction on its own |
| M4 | **Strategy Engine** | Regime-filtered candidate generation with evidence and per-strategy confidence | Size positions; set risk; call the LLM |
| M5 | **Signal Evaluation Service** | Gate, score, rank, de-duplicate, emit setup or NO TRADE | Bypass a gate; emit a setup without a stop |
| M6 | **AI Explanation Service** | Narration and rationale over a frozen context | Compute or alter any number; write to DB; block trading |
| M7 | **Risk Management Engine** | Authoritative sizing and limit enforcement | Accept limits from clients/AI; skip the daily-loss check |
| M8 | **Paper Trading Engine** | Order lifecycle, fills, costs, positions, ledger | Emit a real order; fill without costs; ignore risk approval |
| M9 | **Performance Analytics Service** | Metrics, breakdowns, drawdown, R-distribution | Mutate trades; mix realised and unrealised without labelling |

Cross-cutting: Orchestrator (scan/backtest jobs), Scheduler (candle refresh),
Event Bus (WS fan-out), Audit Service, Config Service.

---

## 7. Worked risk example (defines the expected maths)

Capital ₹5,00,000 · risk 0.5% = ₹2,500 · USD/INR 92.9446 · BTC-USD entry 58,800 · stop 58,600.

| Step | Computation | Result |
| --- | --- | --- |
| Risk per unit (quote) | 58,800 − 58,600 | 200 USD |
| Risk per unit (account) | 200 × 92.9446 | ₹18,588.92 |
| Raw size | 2,500 ÷ 18,588.92 | 0.1345 BTC |
| Notional | 0.1345 × 58,800 | $7,908 ≈ ₹7,35,000 |
| Implied leverage | 7,35,000 ÷ 5,00,000 | 1.47× → **blocked** if max leverage = 1.0× |
| Corrected size at 1× | 5,00,000 ÷ 92.9446 ÷ 58,800 | 0.0915 BTC → risk only ₹1,700 |
| Decision | Size capped → effective risk 0.34% < 0.5% | Allowed, with `size_capped` reason |

This example is a required regression test: the engine must either cap or reject,
never silently exceed leverage, and must report which limit bound it.

---

## 8. Cost model (must be explicit everywhere)

| Component | Default | Source |
| --- | --- | --- |
| Taker fee | 60 bps/side (Coinbase), 26 bps/side (Kraken) | Configurable per venue; conservative defaults |
| Maker fee | 40 bps (Coinbase), 16 bps (Kraken) | Configurable |
| Spread cost | Half-spread paid on entry and exit | From live quote, recorded at fill |
| Slippage | 2 bps market orders; 0 bps limit (with fill-probability caveat) | Configurable; backtests use the same value |
| FX conversion | 0.35% assumed + spread | Configurable; recorded at conversion |
| Round-trip drag | ≈ 120 bps (Coinbase taker) / ≈ 52 bps (Kraken taker) | Derived |

> Fee schedules change. The values above are conservative planning defaults and
> **must be verified against each venue's current published schedule** before the
> cost model is locked. They are stored as config, never hard-coded in strategy
> logic, and every fill records the fee actually applied.

**Gate:** a setup is only valid if expected move to TP1 exceeds
`fees + spread + slippage + min_edge_buffer` (default buffer 20 bps).
This is why the platform will frequently answer NO TRADE — by design.

---

## 9. Product risks and mitigations

| Risk | Impact | Mitigation |
| --- | --- | --- |
| R1 Scalping economics vs fees (C5) | Most 1m setups fail the net-edge gate; product feels idle | Be explicit in UI ("no edge after costs"); prefer Kraken fee tier; support maker-entry strategies; consider 5m/15m as default scan |
| R2 Illiquid INR book (C2) | Trading INR pairs would lose ~113 bps instantly | Analysis restricted to USD pairs; INR is accounting/display only |
| R3 3m timeframe is derived (C1) | Slight mismatch vs native exchange 3m | Deterministic resample of closed 1m; labelled `derived`; backtests use identical logic |
| R4 FX rate is daily (C6) | Small INR P&L drift | Lock FX at entry; record settlement FX; show FX timestamp; warn if older than 24h |
| R5 Single-operator security | Preview URL is the only boundary today | Add authentication before any non-paper or multi-device use |
| R6 LLM hallucination | Confident but wrong narrative | Numbers frozen and cross-checked; fallback template; disclaimers; no tool access |
| R7 Overfitting backtests | False confidence | Bar-based fills, costs always on, walk-forward, report sample size, no parameter auto-tuning in MVP |
| R8 Sandbox limits (C4) | Dev ≠ prod | Local processes now; Docker Compose + Redis specified for production |

---

## 10. Development roadmap

| Phase | Deliverable | Exit criteria |
| --- | --- | --- |
| **0 — Foundation (done)** | Market data service, provenance, Postgres schema, BFF, health | 20 tests green; live + offline states verified |
| **1 — Design (this document)** | PRD, architecture, API/WS specs, schema | Approved by operator |
| **2 — Analysis core** | Indicators, market structure, strategies, signal evaluation, setup math | Deterministic golden-file tests; NO TRADE path proven |
| **3 — Risk + paper trading** | Risk engine, paper broker, ledger, positions | Limit-enforcement tests; no fill without costs |
| **4 — AI narration** | OpenRouter client, schema validation, fallback, caching | Mismatch-rejection test; AI-down path works |
| **5 — Frontend** | App shell, scanner, analysis workspace, charts, trade plan, positions | All states (loading/empty/error/stale) implemented |
| **6 — Journal + analytics** | Journal, metrics, equity curve, breakdowns | Metrics reconcile with ledger to the paisa |
| **7 — Backtesting** | Replay engine + results UI | Same code path as paper; reproducible by hash |
| **8 — Live WS + hardening** | Streaming, rate limits, auth, observability | Load test, auth review, runbook |
| **9 — Production deployment** | Docker Compose, managed Postgres/Redis, backups | One-command deploy; restore drill passed |
| **V2** | Equities (IN/US), forex | Separate PRD; asset-class abstraction already in place |

> **Phase numbering note.** The foundation + market-data work already delivered
> (previously selected as "Phase 1: foundation + market data") is referred to here
> as **Phase 0**. This document is **Phase 1 — Design**. Coding resumes at Phase 2
> only after approval.

---

## 11. MVP acceptance criteria

Each is objectively testable. "Must" items gate release.

**Data integrity**
1. Any candle response with no valid provider returns HTTP 503 and `data_status: "unavailable"`; the UI shows zero prices.
2. No response or stored record contains a value not traceable to a provider call or deterministic derivation.
3. A 3m series is always marked `derived: true` with `derivation: "resample_1m"`, and its OHLCV equals the deterministic aggregate of its three 1m candles.
4. A series older than its SLA triggers failover; if all providers are stale, 503.
5. Every payload exposes `provider`, `data_status`, `fetched_at`, `cached`, `warnings`.

**Analysis**
6. Indicators never read a candle with `open_time` greater than the decision time (property test over random slices).
7. Insufficient warmup yields an explicit omission, never a zero or default value.
8. Every setup has: direction, entry, stop, TP1<TP2<TP3 (or > for shorts), size, R:R per target, score with components, and at least 3 evidence items.
9. A setup whose stop is on the wrong side of entry is rejected by schema validation.
10. When no candidate passes all gates, the response is `no_trade` with a reason per failed gate — not an empty list and not an error.
11. Identical candles + config + engine version produce byte-identical numeric output across runs.

**Risk**
12. Position size never exceeds the configured per-trade risk %; when leverage or exposure caps bind, size is capped and the binding limit is reported.
13. When cumulative daily loss ≥ the daily limit, all new entries are blocked with `DAILY_LOSS_LIMIT` and no setup is marked actionable.
14. The same holds for the weekly limit.
15. No API exists for the LLM to read-modify-write limits; a limit change requires an authenticated operator call and produces an audit record with old/new values.
16. Every setup carries a stop loss; there is no code path producing an entry without one.

**Paper trading**
17. Every fill records fee, spread cost, and slippage; a zero-cost fill is impossible by construction.
18. Partial TPs (50/30/20) close the correct fractions and leave the correct remainder with a moved stop if configured.
19. Ledger balances equal the sum of ledger entries at all times (invariant test after randomised order sequences).
20. There is no broker client, no API key for execution, and `execution_mode == "paper"` is asserted at startup.

**AI**
21. An LLM response that alters entry, stop, target, size, or any risk number is rejected and the fallback explanation is served.
22. With the LLM key absent or the API failing, setup generation and paper trading continue unaffected.
23. Each explanation records model, prompt version, token usage, latency, and source (`llm` | `fallback`).

**Product behaviour**
24. A scan finding nothing returns a clear "no qualified setup" state with reasons, and never fabricates a trade.
25. All data is labelled with its provenance class in the UI, including cached and derived states.
26. Analytics state sample size and warn when n < 30.

---

## 12. Open decisions requiring approval

| # | Decision | Recommendation |
| --- | --- | --- |
| D1 | Default scan timeframes given fee drag | 5m + 15m default; 1m/3m available but expect mostly NO TRADE |
| D2 | Venue for paper fills | Coinbase pricing with Kraken fee tier modelled separately; expose both |
| D3 | Authentication now or later | Add operator auth in Phase 5 before any non-paper work |
| D4 | Universe size | Start with 8 liquid majors; expand after latency baseline |
| D5 | AI budget | Cap at a fixed monthly spend; cache aggressively; fallback always available |
| D6 | Short support depth | Paper shorts now; no margin/borrow modelling until V3 |

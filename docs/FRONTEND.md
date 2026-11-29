# Frontend Architecture — AI Trading Intelligence Platform

| Field | Value |
| --- | --- |
| Document | Frontend v1.0 |
| Status | Design — awaiting approval |
| Companion docs | [PRD](./PRD.md) · [Architecture](./ARCHITECTURE.md) · [API](./API.md) |

---

## 1. Principles

1. **Server-first.** Reads happen in Server Components through the typed server
   client. No engine token, DB URL, or LLM key ever reaches the browser bundle.
2. **Numbers are strings.** Prices and sizes arrive as decimal strings; money as
   minor units. A single `formatMoney` / `formatPrice` layer renders them. No
   accounting arithmetic in components.
3. **Every state is designed.** Loading, empty, no-trade, stale, degraded, and
   error are first-class screens, not afterthoughts.
4. **Density with clarity.** This is a professional tool: tabular numerics,
   monospaced figures, restrained colour. Green/red only for direction and P&L.
5. **Provenance is always visible.** A `DataStatusBadge` accompanies every quote,
   series, setup, and position mark.

---

## 2. Route map

```
/                          Dashboard — equity, risk state, open positions, latest scan
/scanner                   Scan control + live progress + ranked results
/analysis/[symbol]         Analysis workspace (chart, indicators, structure, setup)
/setups                    All setups (filter by status/strategy/timeframe)
/setups/[id]               Setup detail + AI explanation + execute
/positions                 Open and closed positions, manual close
/journal                   Trade journal
/analytics                 Performance, equity curve, breakdowns
/backtests                 Backtest list + launch
/backtests/[id]            Backtest result detail
/settings/account          Capital, currency, display
/settings/risk             Risk limits (versioned, audited)
/settings/data             Providers, freshness, data-quality log
/login                     Operator authentication
```

Route groups:

```
src/app/
  (auth)/login/page.tsx
  (app)/
    layout.tsx            App shell: sidebar, top bar, status strip
    page.tsx              Dashboard
    scanner/page.tsx
    analysis/[symbol]/page.tsx
    setups/page.tsx  setups/[id]/page.tsx
    positions/page.tsx
    journal/page.tsx
    analytics/page.tsx
    backtests/page.tsx  backtests/[id]/page.tsx
    settings/{account,risk,data}/page.tsx
  api/engine/[...path]/route.ts     (BFF, exists)
  api/app/[...path]/route.ts        (session-scoped app API)
  ws/route.ts                       (WebSocket proxy)
```

All app routes are dynamic (`force-dynamic`) because they reflect live account and
market state; no stale static rendering of money.

---

## 3. Layout and shell

```
┌────────────────────────────────────────────────────────────────────────────┐
│ TopBar: [logo] Trading Intelligence      [data status] [engine] [PAPER] [👤]│
├──────────┬─────────────────────────────────────────────────────────────────┤
│ Sidebar  │  Page header: title · context · primary action                   │
│          │  ─────────────────────────────────────────────────────────────  │
│ Dashboard│                                                                 │
│ Scanner  │                        Page content                              │
│ Analysis │                                                                 │
│ Setups   │                                                                 │
│ Positions│                                                                 │
│ Journal  │                                                                 │
│ Analytics│                                                                 │
│ Backtest │                                                                 │
│ Settings │                                                                 │
└──────────┴─────────────────────────────────────────────────────────────────┘
   Risk strip (persistent when a limit is near or breached):
   "Daily loss 78% of limit · 2/3 positions open · New entries allowed"
```

- Sidebar collapses to icons under `md`; becomes a sheet on mobile.
- The status strip is the operator's always-visible safety readout: engine health,
  data freshness, daily/weekly risk usage, kill-switch state.
- Kill switch is a two-step confirm and is visually distinct (amber, not red, to
  avoid implying an emergency when it is a deliberate pause).

---

## 4. Component architecture

```
components/
  layout/        app-shell, sidebar, top-bar, risk-strip, page-header
  data/          data-status-badge, money, price, percent, delta, timestamp
  market/        candle-chart, chart-overlays, ticker-card, depth-spread
  analysis/      indicator-panel, structure-panel, score-breakdown, setup-card
  risk/          risk-gauge, limit-bar, sizing-table, binding-limit-note
  paper/         order-ticket, position-row, position-detail, close-dialog, ledger-table
  scanner/       scan-form, scan-progress, result-table, no-trade-list
  analytics/     metric-grid, equity-chart, breakdown-table, r-histogram
  journal/       journal-form, journal-list, tag-picker
  ai/            explanation-panel, evidence-list, fallback-notice
  ui/            shadcn primitives (existing)
```

### 4.1 Server vs client split

| Concern | Where |
| --- | --- |
| Initial page data | Server Component via `src/lib/engine/server.ts` |
| Live updates | Client `useLiveFeed` hook over `/ws` |
| Mutations | Client → BFF route → engine; optimistic only for non-financial UI |
| Forms | `react-hook-form` + `zod` client mirror of server schema |
| Filters/sort/pagination | URL search params (shareable, back-button safe) |
| Cross-page live state | `zustand` store fed by one WebSocket connection |

One WebSocket connection per tab, owned by `LiveProvider` in the app shell; pages
subscribe to topics through context. Reconnect/backoff and gap detection live in
one place.

### 4.2 Chart architecture

`CandleChart` is the only client-only, dynamically imported module (no SSR).

```
<CandleChart
  symbol timeframe candles
  overlays={ema, vwap, srZones}
  plan={{ entry, stop, tps }}      // setup overlay lines
  markers={fills}                  // trade executions
  height="60vh"
/>
```

- TradingView Lightweight Charts; one instance per chart, series reused on update.
- Resize via `ResizeObserver`; device-pixel-ratio aware.
- Theme read from CSS variables; re-created on theme change.
- Updates throttled to animation frames; no re-render of React tree on tick.
- Price scale formatted per instrument tick size; time axis in operator timezone
  (default Asia/Kolkata) with UTC tooltip.
- Overlays: entry (solid), stop (red dashed), TP1/2/3 (green dashed), S/R zones
  (translucent), fill markers (arrows).
- Chart never computes indicator values; it renders server-provided arrays.

---

## 5. Page specifications

### 5.1 Dashboard `/`

| Block | Content |
| --- | --- |
| Account summary | Equity, realised today, unrealised, capital, currency |
| Risk strip | Daily/weekly usage bars, open positions, entries allowed/blocked |
| Latest scan | Status, setups found, top 3 by score, link to scanner |
| Open positions | Compact table: symbol, dir, size, entry, mark, uP&L, R, stop distance |
| Alerts | Data staleness, provider degradation, AI budget, limit breaches |

Empty: "No scan yet — run your first scan." Error: engine unreachable card with
retry; no numbers shown.

### 5.2 Scanner `/scanner`

- Form: universe, timeframes (1m/3m/5m/15m/1h), min score, include AI.
- On start: progress bar driven by `scan.progress`, per-symbol rows with live
  status, cancel button.
- Results: ranked table (score, symbol, tf, direction, entry, stop, R:R to TP2,
  net edge, data status) and a separate **NO TRADE** panel listing reasons per
  symbol — never hidden.
- Empty (completed, zero setups): explicit "No qualified setups" with the reason
  histogram (e.g. 9 × EDGE_BELOW_COSTS, 5 × SCORE_TOO_LOW).

### 5.3 Analysis workspace `/analysis/[symbol]`

Three-column desktop layout, stacked on mobile:

```
┌───────────────────────────────────────────────┬──────────────────┐
│ Chart (candles + overlays + plan lines)       │ Setup panel      │
│ Timeframe switcher · symbol search            │  decision badge  │
├───────────────────────────────────────────────┤  entry/stop/TPs  │
│ Indicator panel (grouped, warmup-aware)       │  R:R · score     │
├───────────────────────────────────────────────┤  cost breakdown  │
│ Structure panel (swings, BOS/CHoCH, zones)    │  risk sizing     │
│                                               │  [Paper trade]   │
│                                               │ AI explanation   │
└───────────────────────────────────────────────┴──────────────────┘
```

- `NO TRADE` renders a calm, neutral state with reasons and a "why" expander.
- Score breakdown is a small stacked bar with weights and values.
- Execute button is disabled with a tooltip explaining the blocking limit when
  risk rejects; the reason is never a generic "unavailable".
- Stale data shows a banner and disables execution.

### 5.4 Setups `/setups`, `/setups/[id]`

- List: filters (status, strategy, timeframe, symbol, score range), sortable.
- Detail: full plan, evidence list, AI panel (with `fallback` notice when
  applicable), risk assessment, execute/dismiss, expiry countdown.

### 5.5 Positions `/positions`

- Open: live mark and uP&L via WS, stop distance in R, TP progress (which targets
  hit), close (full/partial) and move-stop actions with confirmation.
- Closed: trade table with net P&L, R, MAE/MFE, exit reason; link to journal.
- Partial close dialog shows the resulting remaining size and new R before confirm.

### 5.6 Analytics `/analytics`

- Metric grid with sample-size badge; warning banner when n < 30.
- Equity curve (realised vs marked, clearly separated).
- Breakdown tables with sparkline bars; R-distribution histogram.
- Every chart has a "how computed" disclosure linking to the metric definition.

### 5.7 Settings

- Account: capital (INR minor units input), display currency, timezone.
- Risk: all limits with server hard caps shown as hints; save creates a new
  version and shows a diff of old → new before confirming.
- Data: provider table, freshness SLAs, recent data-quality events, FX status.

---

## 6. UI state matrix (required for every data surface)

| State | Treatment |
| --- | --- |
| Loading | Skeleton with the real layout's dimensions; never a spinner-only blank |
| Empty | Explains what would appear and the action to create it |
| No trade | Neutral info panel with reasons; distinct from empty and error |
| Stale | Amber banner: what is stale, since when, and what is blocked |
| Degraded | Provider/LLM degradation notice; affected features disabled with reason |
| Error | Red card with code, human message, retry, and request id for support |
| Partial | "Partial results" badge when a scan was cancelled or gaps exist |
| Offline (WS down) | "Live updates paused — reconnecting" with last-updated timestamp |

Rule: a surface never silently shows zeros or placeholders that could be mistaken
for real data.

---

## 7. Design system

| Token | Usage |
| --- | --- |
| Background | `oklch(0.145 0 0)` dark base; cards one step lighter |
| Text | Foreground + muted-foreground for secondary labels |
| Long / positive | Emerald 400/500, used for direction, TP, profit |
| Short / negative | Red 400/500, used for direction, SL, loss |
| Warning | Amber 400 — stale data, near-limit, degraded |
| Info | Sky 400 — derived data, historical, neutral notices |
| Numerics | Geist Mono, tabular-nums, right-aligned in tables |
| Radius | 0.625rem (`--radius`), consistent with shadcn |
| Spacing | 4px scale; 24px card padding; 16px grid gaps |

Typography: Geist Sans for UI, Geist Mono for all numbers. Prices always fixed
decimals per instrument; P&L always signed with a plus for gains.

Accessibility: AA contrast, visible focus rings, `aria-live="polite"` on scan
progress and risk alerts, table headers with `scope`, dialogs trap focus, all
actions keyboard-reachable, no colour-only meaning (icons/labels accompany).

---

## 8. Data fetching and caching

| Data | Strategy |
| --- | --- |
| Account, risk profile | Server read per navigation; revalidate on mutation |
| Market candles (initial) | Server read; then WS `market.candle` appends |
| Ticker | WS only after initial server value; 4 Hz coalesced |
| Scan results | Server read + WS progress/items during a run |
| Positions | Server read + WS mark updates |
| Analytics | Server read with `from/to` in URL; no client cache |
| AI explanation | Server read; `POST /explain` on demand, then cached |

No client-side persistence of financial data. No `localStorage` for anything
except UI preferences (sidebar state, chart height).

---

## 9. Performance budgets

| Budget | Target |
| --- | --- |
| First contentful paint (dashboard) | < 1.2 s on preview host |
| Route transition | < 300 ms with skeletons |
| Chart first render | < 400 ms for 500 candles |
| WS message handling | < 4 ms per tick, no React re-render of the page tree |
| Bundle: chart chunk | Lazily loaded, not in the initial route bundle |
| Tables | Virtualised beyond 100 rows |

---

## 10. Frontend testing

| Level | Coverage |
| --- | --- |
| Unit | Formatters (money, price, R), zod schemas, state reducers |
| Component | Setup card states, no-trade panel, risk strip, data badge (Testing Library) |
| Visual | Storybook snapshots for the eight UI states per surface |
| E2E | Scan → setup → paper order → close → analytics (Playwright) |
| A11y | axe checks on every route in CI |
| Contract | Generated types from OpenAPI; `tsc --noEmit` gate |

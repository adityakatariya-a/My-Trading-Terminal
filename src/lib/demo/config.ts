import { DEMO_AS_OF } from "./provenance";

export interface WatchlistConfig {
  id: string;
  name: string;
  symbols: string[];
  enabled: boolean;
}

export interface StrategyConfig {
  key: string;
  label: string;
  description: string;
  enabled: boolean;
  timeframes: string[];
  minScore: number;
  params: Array<{ label: string; value: string }>;
}

export interface ProviderConfig {
  name: string;
  role: "primary" | "fallback" | "fx" | "ai";
  status: "connected" | "degraded" | "not_configured";
  latencyMs: number | null;
  detail: string;
  requiresKey: boolean;
}

export interface AiConfig {
  enabled: boolean;
  provider: string;
  model: string;
  promptVersion: string;
  monthlyBudgetMinor: number;
  spentMinor: number;
  cacheHitRate: number;
  dailyCapRequests: number;
  requestsToday: number;
}

export const accountConfig = {
  name: "Personal Trading Account",
  owner: "Operator",
  baseCurrency: "INR" as const,
  displayCurrency: "INR" as const,
  timezone: "Asia/Kolkata",
  capitalMinor: 50_000_000,
  executionMode: "paper" as const,
  createdAt: "2026-11-01T05:30:00Z",
  asOf: DEMO_AS_OF,
};

export const riskConfig = {
  riskPerTradeBps: 50,
  maxLeverageBps: 10_000,
  dailyLossLimitMinor: 1_000_000,
  weeklyLossLimitMinor: 2_500_000,
  maxPositions: 4,
  maxSymbolPositions: 1,
  minRr: 1.2,
  maxSpreadBps: 5,
  minNetEdgeBps: 20,
  minScore: 65,
  killSwitch: false,
  version: 3,
  updatedAt: "2026-11-24T09:12:00Z",
};

export const watchlists: WatchlistConfig[] = [
  {
    id: "wl_core",
    name: "Core majors",
    symbols: ["BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD"],
    enabled: true,
  },
  {
    id: "wl_alts",
    name: "Large-cap alts",
    symbols: ["AVAX-USD", "LINK-USD", "DOT-USD", "NEAR-USD", "ADA-USD"],
    enabled: true,
  },
  {
    id: "wl_memes",
    name: "High beta",
    symbols: ["DOGE-USD", "MATIC-USD", "ARB-USD", "OP-USD"],
    enabled: false,
  },
];

export const strategyConfigs: StrategyConfig[] = [
  {
    key: "ema_pullback",
    label: "EMA pullback",
    description: "Continuation entries on a pullback into the EMA21 band while trend alignment holds.",
    enabled: true,
    timeframes: ["5m", "15m"],
    minScore: 70,
    params: [
      { label: "Fast / mid / slow EMA", value: "9 / 21 / 50" },
      { label: "Pullback tolerance", value: "0.25 × ATR" },
      { label: "Trend confirmation", value: "1 higher timeframe" },
    ],
  },
  {
    key: "vwap_mean_reversion",
    label: "VWAP mean reversion",
    description: "Fades extensions from session VWAP when the market is ranging and volatility is low.",
    enabled: true,
    timeframes: ["1m", "3m", "5m"],
    minScore: 65,
    params: [
      { label: "Extension threshold", value: "1.5 × ATR from VWAP" },
      { label: "Regime requirement", value: "range, low volatility" },
      { label: "Max spread", value: "5 bps" },
    ],
  },
  {
    key: "range_breakout_retest",
    label: "Range breakout retest",
    description: "Break of a compressed range, entry on the retest with volume confirmation.",
    enabled: true,
    timeframes: ["5m", "15m", "1h"],
    minScore: 72,
    params: [
      { label: "Compression threshold", value: "Bollinger width < 30th pct" },
      { label: "Volume confirmation", value: "≥ 1.3× relative volume" },
      { label: "Retest window", value: "3 bars" },
    ],
  },
  {
    key: "liquidity_sweep_reversal",
    label: "Liquidity sweep reversal",
    description: "Reversal after a wick takes out a swing level and price closes back inside.",
    enabled: false,
    timeframes: ["5m", "15m"],
    minScore: 68,
    params: [
      { label: "Sweep confirmation", value: "close back inside within 2 bars" },
      { label: "Swing lookback", value: "20 bars" },
      { label: "Regime requirement", value: "any, needs sweep" },
    ],
  },
];

export const providerConfigs: ProviderConfig[] = [
  {
    name: "Coinbase Exchange",
    role: "primary",
    status: "connected",
    latencyMs: 36,
    detail: "Public candles and ticker for USD pairs. 300 candles per request.",
    requiresKey: false,
  },
  {
    name: "Kraken",
    role: "fallback",
    status: "connected",
    latencyMs: 81,
    detail: "Automatic failover. 720 rows per request. XBT pair mapping.",
    requiresKey: false,
  },
  {
    name: "open.er-api.com",
    role: "fx",
    status: "connected",
    latencyMs: 212,
    detail: "USD → INR reference rate, daily cadence. Tagged delayed.",
    requiresKey: false,
  },
  {
    name: "OpenRouter",
    role: "ai",
    status: "not_configured",
    latencyMs: null,
    detail: "LLM narration. Requires LLM_API_KEY. Falls back to deterministic template.",
    requiresKey: true,
  },
];

export const aiConfig: AiConfig = {
  enabled: false,
  provider: "OpenRouter",
  model: "anthropic/claude-3.5-sonnet",
  promptVersion: "explain-v1.2",
  monthlyBudgetMinor: 200_000,
  spentMinor: 0,
  cacheHitRate: 0,
  dailyCapRequests: 200,
  requestsToday: 0,
};

export const availableSymbols = [
  "BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD", "DOGE-USD",
  "ADA-USD", "LINK-USD", "AVAX-USD", "DOT-USD", "NEAR-USD",
];

import type { Direction, SignalStatus } from "./provenance";

export interface ScanRow {
  id: string;
  symbol: string;
  name: string;
  exchange: "Coinbase" | "Kraken";
  market: "Crypto";
  price: number;
  change24hPct: number;
  direction: Direction | "neutral";
  strategy: string;
  strategyLabel: string;
  timeframe: string;
  entry: number | null;
  stop: number | null;
  takeProfit: number | null;
  rr: number | null;
  score: number;
  status: SignalStatus | "watching" | "no_trade";
  netEdgeBps: number | null;
  spreadBps: number;
  dataStatus: "live" | "delayed";
  reason?: string;
}

export const SCAN_AS_OF = "2026-11-29T13:02:00Z";

export const scanRows: ScanRow[] = [
  {
    id: "sc_r01", symbol: "BTC-USD", name: "Bitcoin", exchange: "Coinbase", market: "Crypto",
    price: 58_812.4, change24hPct: 1.42, direction: "long", strategy: "ema_pullback",
    strategyLabel: "EMA pullback", timeframe: "15m", entry: 58_760, stop: 58_420,
    takeProfit: 59_540, rr: 2.29, score: 86, status: "active", netEdgeBps: 118,
    spreadBps: 0.02, dataStatus: "live",
  },
  {
    id: "sc_r02", symbol: "ETH-USD", name: "Ethereum", exchange: "Coinbase", market: "Crypto",
    price: 3_028.55, change24hPct: -0.84, direction: "short", strategy: "liquidity_sweep_reversal",
    strategyLabel: "Liquidity sweep reversal", timeframe: "5m", entry: 3_042.1, stop: 3_062.4,
    takeProfit: 2_995, rr: 2.31, score: 81, status: "executed", netEdgeBps: 96,
    spreadBps: 0.03, dataStatus: "live",
  },
  {
    id: "sc_r03", symbol: "SOL-USD", name: "Solana", exchange: "Coinbase", market: "Crypto",
    price: 142.05, change24hPct: 0.36, direction: "long", strategy: "range_breakout_retest",
    strategyLabel: "Range breakout retest", timeframe: "5m", entry: 142.85, stop: 140.9,
    takeProfit: 145.8, rr: 1.51, score: 72, status: "executed", netEdgeBps: 74,
    spreadBps: 0.04, dataStatus: "live",
  },
  {
    id: "sc_r04", symbol: "LINK-USD", name: "Chainlink", exchange: "Kraken", market: "Crypto",
    price: 14.62, change24hPct: 2.18, direction: "short", strategy: "liquidity_sweep_reversal",
    strategyLabel: "Liquidity sweep reversal", timeframe: "15m", entry: 14.62, stop: 14.81,
    takeProfit: 14.24, rr: 2.0, score: 74, status: "active", netEdgeBps: 81,
    spreadBps: 0.07, dataStatus: "live",
  },
  {
    id: "sc_r05", symbol: "AVAX-USD", name: "Avalanche", exchange: "Kraken", market: "Crypto",
    price: 38.42, change24hPct: 3.05, direction: "long", strategy: "vwap_mean_reversion",
    strategyLabel: "VWAP mean reversion", timeframe: "5m", entry: 38.42, stop: 38.05,
    takeProfit: 38.98, rr: 1.51, score: 69, status: "active", netEdgeBps: 41,
    spreadBps: 0.09, dataStatus: "live",
  },
  {
    id: "sc_r06", symbol: "XRP-USD", name: "XRP", exchange: "Coinbase", market: "Crypto",
    price: 2.191, change24hPct: -1.24, direction: "long", strategy: "range_breakout_retest",
    strategyLabel: "Range breakout retest", timeframe: "3m", entry: 2.184, stop: 2.162,
    takeProfit: 2.221, rr: 1.68, score: 66, status: "expired", netEdgeBps: 36,
    spreadBps: 0.12, dataStatus: "delayed",
  },
  {
    id: "sc_r07", symbol: "DOGE-USD", name: "Dogecoin", exchange: "Kraken", market: "Crypto",
    price: 0.1802, change24hPct: -2.41, direction: "long", strategy: "ema_pullback",
    strategyLabel: "EMA pullback", timeframe: "5m", entry: 0.1842, stop: 0.1815,
    takeProfit: 0.1892, rr: 1.85, score: 63, status: "invalidated", netEdgeBps: 29,
    spreadBps: 0.15, dataStatus: "live",
  },
  {
    id: "sc_r08", symbol: "ADA-USD", name: "Cardano", exchange: "Coinbase", market: "Crypto",
    price: 0.9176, change24hPct: 0.72, direction: "neutral", strategy: "vwap_mean_reversion",
    strategyLabel: "VWAP mean reversion", timeframe: "15m", entry: null, stop: null,
    takeProfit: null, rr: null, score: 41, status: "no_trade", netEdgeBps: null,
    spreadBps: 0.18, dataStatus: "live",
    reason: "EDGE_BELOW_COSTS — expected 18 bps move vs 59 bps round-trip cost",
  },
  {
    id: "sc_r09", symbol: "MATIC-USD", name: "Polygon", exchange: "Kraken", market: "Crypto",
    price: 0.4721, change24hPct: 1.88, direction: "neutral", strategy: "range_breakout_retest",
    strategyLabel: "Range breakout retest", timeframe: "5m", entry: null, stop: null,
    takeProfit: null, rr: null, score: 52, status: "watching", netEdgeBps: null,
    spreadBps: 0.21, dataStatus: "live",
    reason: "WAITING — range compression 0.6 ATR, breakout not confirmed",
  },
  {
    id: "sc_r10", symbol: "DOT-USD", name: "Polkadot", exchange: "Coinbase", market: "Crypto",
    price: 7.418, change24hPct: -0.42, direction: "short", strategy: "ema_pullback",
    strategyLabel: "EMA pullback", timeframe: "15m", entry: 7.462, stop: 7.548,
    takeProfit: 7.312, rr: 1.74, score: 71, status: "active", netEdgeBps: 63,
    spreadBps: 0.11, dataStatus: "live",
  },
  {
    id: "sc_r11", symbol: "ATOM-USD", name: "Cosmos", exchange: "Kraken", market: "Crypto",
    price: 9.284, change24hPct: 0.94, direction: "neutral", strategy: "liquidity_sweep_reversal",
    strategyLabel: "Liquidity sweep reversal", timeframe: "5m", entry: null, stop: null,
    takeProfit: null, rr: null, score: 48, status: "no_trade", netEdgeBps: null,
    spreadBps: 0.24, dataStatus: "live",
    reason: "SCORE_TOO_LOW — 48 < 65 minimum",
  },
  {
    id: "sc_r12", symbol: "NEAR-USD", name: "NEAR", exchange: "Coinbase", market: "Crypto",
    price: 5.182, change24hPct: 4.12, direction: "long", strategy: "ema_pullback",
    strategyLabel: "EMA pullback", timeframe: "15m", entry: 5.168, stop: 5.092,
    takeProfit: 5.324, rr: 2.05, score: 77, status: "active", netEdgeBps: 88,
    spreadBps: 0.13, dataStatus: "live",
  },
  {
    id: "sc_r13", symbol: "APT-USD", name: "Aptos", exchange: "Kraken", market: "Crypto",
    price: 9.842, change24hPct: -1.68, direction: "short", strategy: "range_breakout_retest",
    strategyLabel: "Range breakout retest", timeframe: "15m", entry: 9.876, stop: 10.014,
    takeProfit: 9.604, rr: 1.97, score: 70, status: "active", netEdgeBps: 58,
    spreadBps: 0.16, dataStatus: "live",
  },
  {
    id: "sc_r14", symbol: "ARB-USD", name: "Arbitrum", exchange: "Coinbase", market: "Crypto",
    price: 0.8241, change24hPct: 2.72, direction: "long", strategy: "vwap_mean_reversion",
    strategyLabel: "VWAP mean reversion", timeframe: "5m", entry: 0.8218, stop: 0.8142,
    takeProfit: 0.8364, rr: 1.92, score: 67, status: "active", netEdgeBps: 44,
    spreadBps: 0.19, dataStatus: "live",
  },
  {
    id: "sc_r15", symbol: "OP-USD", name: "Optimism", exchange: "Kraken", market: "Crypto",
    price: 1.918, change24hPct: 0.21, direction: "neutral", strategy: "ema_pullback",
    strategyLabel: "EMA pullback", timeframe: "1h", entry: null, stop: null,
    takeProfit: null, rr: null, score: 45, status: "no_trade", netEdgeBps: null,
    spreadBps: 0.22, dataStatus: "live",
    reason: "VOLATILITY_OUT_OF_BAND — ATR percentile 12 (need 20–95)",
  },
  {
    id: "sc_r16", symbol: "INJ-USD", name: "Injective", exchange: "Coinbase", market: "Crypto",
    price: 24.18, change24hPct: -0.88, direction: "neutral", strategy: "range_breakout_retest",
    strategyLabel: "Range breakout retest", timeframe: "1h", entry: null, stop: null,
    takeProfit: null, rr: null, score: 55, status: "watching", netEdgeBps: null,
    spreadBps: 0.14, dataStatus: "live",
    reason: "WAITING — retest of 24.05 not yet reached",
  },
];

export const scanStats = {
  evaluated: scanRows.length,
  setups: scanRows.filter((row) => row.status === "active" || row.status === "executed").length,
  noTrade: scanRows.filter((row) => row.status === "no_trade").length,
  watching: scanRows.filter((row) => row.status === "watching").length,
  durationMs: 8_420,
  asOf: SCAN_AS_OF,
};

export const strategyOptions = [
  { value: "all", label: "All strategies" },
  { value: "ema_pullback", label: "EMA pullback" },
  { value: "vwap_mean_reversion", label: "VWAP mean reversion" },
  { value: "range_breakout_retest", label: "Range breakout retest" },
  { value: "liquidity_sweep_reversal", label: "Liquidity sweep reversal" },
];

export const timeframeOptions = [
  { value: "all", label: "All timeframes" },
  { value: "1m", label: "1m" },
  { value: "3m", label: "3m" },
  { value: "5m", label: "5m" },
  { value: "15m", label: "15m" },
  { value: "1h", label: "1h" },
];

export const marketOptions = [
  { value: "all", label: "All markets" },
  { value: "Crypto", label: "Crypto" },
];

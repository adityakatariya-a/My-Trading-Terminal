import {
  DEMO_AS_OF,
  FX_USD_INR,
  toInrMinor,
  type Direction,
  type SignalStatus,
} from "./provenance";

export interface OpenPosition {
  id: string;
  symbol: string;
  direction: Direction;
  strategy: string;
  timeframe: string;
  entry: number;
  stop: number;
  takeProfits: [number, number, number];
  size: number;
  mark: number;
  openedAt: string;
  score: number;
  targetsHit: number;
  setupId: string;
}

export interface ClosedTrade {
  id: string;
  symbol: string;
  direction: Direction;
  strategy: string;
  timeframe: string;
  entry: number;
  exit: number;
  size: number;
  riskMinor: number;
  feesMinor: number;
  netMinor: number;
  r: number;
  openedAt: string;
  closedAt: string;
  exitReason: "take_profit" | "stop_loss" | "manual" | "expired";
  score: number;
  signalId: string | null;
}

export interface Signal {
  id: string;
  symbol: string;
  exchange: "Coinbase" | "Kraken";
  direction: Direction;
  strategy: string;
  strategyLabel: string;
  timeframe: string;
  entry: number;
  stop: number;
  takeProfits: [number, number, number];
  size: number;
  score: number;
  status: SignalStatus;
  createdAt: string;
  expiresAt: string;
  netEdgeBps: number;
  costBps: number;
  dataStatus: "live" | "delayed";
  invalidation: string;
  executedPositionId?: string;
}

export const CAPITAL_MINOR = 50_000_000;
export const RISK_PER_TRADE_BPS = 50;
export const DAILY_LOSS_LIMIT_MINOR = 1_000_000;
export const WEEKLY_LOSS_LIMIT_MINOR = 2_500_000;
export const MAX_LEVERAGE_BPS = 10_000;
export const MAX_POSITIONS = 4;

const RISK_PER_TRADE_MINOR = (CAPITAL_MINOR * RISK_PER_TRADE_BPS) / 10_000;

export const openPositions: OpenPosition[] = [
  {
    id: "po_01J9A1",
    symbol: "BTC-USD",
    direction: "long",
    strategy: "ema_pullback",
    timeframe: "5m",
    entry: 58_420,
    stop: 58_180,
    takeProfits: [58_760, 59_100, 59_440],
    size: 0.025,
    mark: 58_812.4,
    openedAt: "2026-11-29T11:42:00Z",
    score: 84,
    targetsHit: 1,
    setupId: "st_01J9A1",
  },
  {
    id: "po_01J9B4",
    symbol: "ETH-USD",
    direction: "short",
    strategy: "liquidity_sweep_reversal",
    timeframe: "5m",
    entry: 3_042.1,
    stop: 3_062.4,
    takeProfits: [3_015, 2_995, 2_970],
    size: 0.55,
    mark: 3_028.55,
    openedAt: "2026-11-29T12:18:00Z",
    score: 81,
    targetsHit: 0,
    setupId: "st_01J9B4",
  },
  {
    id: "po_01J9C7",
    symbol: "SOL-USD",
    direction: "long",
    strategy: "range_breakout_retest",
    timeframe: "5m",
    entry: 142.85,
    stop: 140.9,
    takeProfits: [144.2, 145.8, 147.5],
    size: 12,
    mark: 142.05,
    openedAt: "2026-11-29T12:34:00Z",
    score: 72,
    targetsHit: 0,
    setupId: "st_01J9C7",
  },
];

interface ClosedRow {
  symbol: string;
  direction: Direction;
  strategy: string;
  timeframe: string;
  entry: number;
  exit: number;
  size: number;
  r: number;
  fees: number;
  openedAt: string;
  closedAt: string;
  exitReason: ClosedTrade["exitReason"];
  score: number;
}

const closedRows: ClosedRow[] = [
  { symbol: "BTC-USD", direction: "long", strategy: "ema_pullback", timeframe: "5m", entry: 57_180, exit: 57_540, size: 0.031, r: 1.35, fees: 268, openedAt: "2026-11-29T06:12:00Z", closedAt: "2026-11-29T07:05:00Z", exitReason: "take_profit", score: 82 },
  { symbol: "ETH-USD", direction: "short", strategy: "vwap_mean_reversion", timeframe: "5m", entry: 3_012.4, exit: 3_021.9, size: 0.62, r: -0.75, fees: 232, openedAt: "2026-11-29T08:20:00Z", closedAt: "2026-11-29T08:51:00Z", exitReason: "stop_loss", score: 68 },
  { symbol: "SOL-USD", direction: "long", strategy: "range_breakout_retest", timeframe: "15m", entry: 140.2, exit: 142.15, size: 14.5, r: 1.05, fees: 198, openedAt: "2026-11-29T09:30:00Z", closedAt: "2026-11-29T10:44:00Z", exitReason: "take_profit", score: 76 },
  { symbol: "LINK-USD", direction: "long", strategy: "ema_pullback", timeframe: "5m", entry: 14.18, exit: 14.41, size: 320, r: 1.1, fees: 176, openedAt: "2026-11-27T13:05:00Z", closedAt: "2026-11-27T14:02:00Z", exitReason: "take_profit", score: 74 },
  { symbol: "XRP-USD", direction: "short", strategy: "liquidity_sweep_reversal", timeframe: "5m", entry: 2.192, exit: 2.201, size: 2_400, r: -0.62, fees: 154, openedAt: "2026-11-27T15:10:00Z", closedAt: "2026-11-27T15:38:00Z", exitReason: "stop_loss", score: 66 },
  { symbol: "AVAX-USD", direction: "long", strategy: "range_breakout_retest", timeframe: "15m", entry: 37.6, exit: 39.05, size: 118, r: 1.85, fees: 210, openedAt: "2026-11-27T16:20:00Z", closedAt: "2026-11-27T18:12:00Z", exitReason: "take_profit", score: 79 },
  { symbol: "BTC-USD", direction: "short", strategy: "vwap_mean_reversion", timeframe: "5m", entry: 58_940, exit: 58_610, size: 0.028, r: 1.6, fees: 246, openedAt: "2026-11-25T07:40:00Z", closedAt: "2026-11-25T08:26:00Z", exitReason: "take_profit", score: 77 },
  { symbol: "DOGE-USD", direction: "long", strategy: "ema_pullback", timeframe: "5m", entry: 0.1842, exit: 0.1801, size: 12_400, r: -0.88, fees: 132, openedAt: "2026-11-25T10:05:00Z", closedAt: "2026-11-25T10:33:00Z", exitReason: "stop_loss", score: 61 },
  { symbol: "ETH-USD", direction: "long", strategy: "ema_pullback", timeframe: "15m", entry: 2_982.5, exit: 3_031.2, size: 0.58, r: 0.85, fees: 224, openedAt: "2026-11-24T12:15:00Z", closedAt: "2026-11-24T13:48:00Z", exitReason: "manual", score: 71 },
  { symbol: "ADA-USD", direction: "short", strategy: "liquidity_sweep_reversal", timeframe: "5m", entry: 0.9124, exit: 0.9208, size: 1_850, r: -1.02, fees: 118, openedAt: "2026-11-24T14:20:00Z", closedAt: "2026-11-24T14:52:00Z", exitReason: "stop_loss", score: 58 },
  { symbol: "SOL-USD", direction: "short", strategy: "vwap_mean_reversion", timeframe: "5m", entry: 146.8, exit: 144.95, size: 13.2, r: 1.25, fees: 186, openedAt: "2026-11-22T09:10:00Z", closedAt: "2026-11-22T09:58:00Z", exitReason: "take_profit", score: 73 },
  { symbol: "BTC-USD", direction: "long", strategy: "range_breakout_retest", timeframe: "15m", entry: 57_400, exit: 57_180, size: 0.027, r: -0.7, fees: 238, openedAt: "2026-11-22T11:30:00Z", closedAt: "2026-11-22T12:14:00Z", exitReason: "stop_loss", score: 64 },
  { symbol: "AVAX-USD", direction: "short", strategy: "liquidity_sweep_reversal", timeframe: "5m", entry: 39.4, exit: 38.82, size: 96, r: 0.95, fees: 164, openedAt: "2026-11-20T13:05:00Z", closedAt: "2026-11-20T13:41:00Z", exitReason: "take_profit", score: 70 },
  { symbol: "LINK-USD", direction: "long", strategy: "ema_pullback", timeframe: "15m", entry: 13.72, exit: 13.61, size: 280, r: -0.85, fees: 148, openedAt: "2026-11-20T15:20:00Z", closedAt: "2026-11-20T16:35:00Z", exitReason: "stop_loss", score: 62 },
  { symbol: "ETH-USD", direction: "short", strategy: "liquidity_sweep_reversal", timeframe: "5m", entry: 3_088.2, exit: 3_041.5, size: 0.49, r: 1.95, fees: 206, openedAt: "2026-11-18T08:40:00Z", closedAt: "2026-11-18T09:22:00Z", exitReason: "take_profit", score: 85 },
  { symbol: "XRP-USD", direction: "long", strategy: "vwap_mean_reversion", timeframe: "5m", entry: 2.164, exit: 2.158, size: 2_100, r: -0.55, fees: 142, openedAt: "2026-11-18T11:15:00Z", closedAt: "2026-11-18T11:39:00Z", exitReason: "stop_loss", score: 57 },
  { symbol: "BTC-USD", direction: "long", strategy: "ema_pullback", timeframe: "15m", entry: 56_180, exit: 56_520, size: 0.029, r: 1.05, fees: 244, openedAt: "2026-11-15T07:05:00Z", closedAt: "2026-11-15T08:30:00Z", exitReason: "take_profit", score: 78 },
  { symbol: "SOL-USD", direction: "long", strategy: "range_breakout_retest", timeframe: "5m", entry: 138.4, exit: 135.6, size: 11.8, r: -1.29, fees: 172, openedAt: "2026-11-15T10:20:00Z", closedAt: "2026-11-15T11:02:00Z", exitReason: "stop_loss", score: 63 },
  { symbol: "DOGE-USD", direction: "long", strategy: "ema_pullback", timeframe: "5m", entry: 0.1791, exit: 0.1828, size: 14_200, r: 1.4, fees: 126, openedAt: "2026-11-12T12:30:00Z", closedAt: "2026-11-12T13:15:00Z", exitReason: "take_profit", score: 75 },
  { symbol: "ETH-USD", direction: "long", strategy: "vwap_mean_reversion", timeframe: "5m", entry: 2_948.6, exit: 2_941.2, size: 0.53, r: -0.68, fees: 214, openedAt: "2026-11-12T15:05:00Z", closedAt: "2026-11-12T15:31:00Z", exitReason: "stop_loss", score: 60 },
  { symbol: "AVAX-USD", direction: "long", strategy: "ema_pullback", timeframe: "15m", entry: 36.2, exit: 36.85, size: 104, r: 1.15, fees: 156, openedAt: "2026-11-08T09:20:00Z", closedAt: "2026-11-08T10:44:00Z", exitReason: "take_profit", score: 72 },
  { symbol: "BTC-USD", direction: "short", strategy: "liquidity_sweep_reversal", timeframe: "5m", entry: 57_920, exit: 58_180, size: 0.026, r: -0.8, fees: 228, openedAt: "2026-11-08T13:10:00Z", closedAt: "2026-11-08T13:47:00Z", exitReason: "stop_loss", score: 67 },
  { symbol: "LINK-USD", direction: "short", strategy: "vwap_mean_reversion", timeframe: "5m", entry: 14.05, exit: 13.88, size: 300, r: 0.9, fees: 152, openedAt: "2026-11-03T11:05:00Z", closedAt: "2026-11-03T11:42:00Z", exitReason: "take_profit", score: 69 },
  { symbol: "SOL-USD", direction: "long", strategy: "ema_pullback", timeframe: "15m", entry: 134.8, exit: 136.4, size: 12.6, r: 1.5, fees: 168, openedAt: "2026-11-03T14:20:00Z", closedAt: "2026-11-03T15:51:00Z", exitReason: "take_profit", score: 80 },
];

export const closedTrades: ClosedTrade[] = closedRows.map((row, index) => {
  const netMinor = Math.round(row.r * RISK_PER_TRADE_MINOR);
  return {
    id: `tr_${String(index + 1).padStart(3, "0")}`,
    symbol: row.symbol,
    direction: row.direction,
    strategy: row.strategy,
    timeframe: row.timeframe,
    entry: row.entry,
    exit: row.exit,
    size: row.size,
    riskMinor: RISK_PER_TRADE_MINOR,
    feesMinor: Math.round(row.fees * 100),
    netMinor,
    r: row.r,
    openedAt: row.openedAt,
    closedAt: row.closedAt,
    exitReason: row.exitReason,
    score: row.score,
    signalId: null,
  };
});

export function unrealisedUsd(position: OpenPosition): number {
  const delta =
    position.direction === "long"
      ? position.mark - position.entry
      : position.entry - position.mark;
  return delta * position.size;
}

export function positionNotionalInr(position: OpenPosition): number {
  return Math.round(position.mark * position.size * FX_USD_INR * 100);
}

export function positionOpenRiskInr(position: OpenPosition): number {
  return Math.round(Math.abs(position.entry - position.stop) * position.size * FX_USD_INR * 100);
}

export const unrealisedMinor = openPositions.reduce(
  (sum, position) => sum + toInrMinor(unrealisedUsd(position)),
  0,
);

export const exposureMinor = openPositions.reduce(
  (sum, position) => sum + positionNotionalInr(position),
  0,
);

export const openRiskMinor = openPositions.reduce(
  (sum, position) => sum + positionOpenRiskInr(position),
  0,
);

const wins = closedTrades.filter((trade) => trade.netMinor > 0);
const losses = closedTrades.filter((trade) => trade.netMinor < 0);
const grossWin = wins.reduce((sum, trade) => sum + trade.netMinor, 0);
const grossLoss = Math.abs(losses.reduce((sum, trade) => sum + trade.netMinor, 0));
const netRealised = grossWin - grossLoss;

function sumSince(isoDatePrefix: string): number {
  return closedTrades
    .filter((trade) => trade.closedAt >= isoDatePrefix)
    .reduce((sum, trade) => sum + trade.netMinor, 0);
}

const todayPnl = sumSince("2026-11-29");
const weekPnl = sumSince("2026-11-24");
const monthPnl = netRealised;

const ordered = [...closedTrades].sort((a, b) => (a.closedAt < b.closedAt ? -1 : 1));
let running = CAPITAL_MINOR;
let peak = CAPITAL_MINOR;
let maxDrawdownMinor = 0;
const equityPoints = ordered.map((trade) => {
  running += trade.netMinor;
  peak = Math.max(peak, running);
  maxDrawdownMinor = Math.min(maxDrawdownMinor, running - peak);
  return { at: trade.closedAt, equityMinor: running };
});

const avgWinR = wins.length
  ? wins.reduce((sum, trade) => sum + trade.r, 0) / wins.length
  : 0;
const avgLossR = losses.length
  ? losses.reduce((sum, trade) => sum + trade.r, 0) / losses.length
  : 0;

export const metrics = {
  capitalMinor: CAPITAL_MINOR,
  equityMinor: CAPITAL_MINOR + netRealised + unrealisedMinor,
  todayPnlMinor: todayPnl,
  weekPnlMinor: weekPnl,
  monthPnlMinor: monthPnl,
  unrealisedMinor,
  exposureMinor,
  openRiskMinor,
  exposurePct: (exposureMinor / CAPITAL_MINOR) * 100,
  openRiskPct: (openRiskMinor / CAPITAL_MINOR) * 100,
  trades: closedTrades.length,
  wins: wins.length,
  losses: losses.length,
  winRate: (wins.length / closedTrades.length) * 100,
  grossWinMinor: grossWin,
  grossLossMinor: grossLoss,
  profitFactor: grossLoss === 0 ? 0 : grossWin / grossLoss,
  expectancyR: (grossWin - grossLoss) / RISK_PER_TRADE_MINOR / closedTrades.length,
  avgWinR,
  avgLossR,
  payoff: avgLossR === 0 ? 0 : Math.abs(avgWinR / avgLossR),
  maxDrawdownMinor,
  dailyLossLimitMinor: DAILY_LOSS_LIMIT_MINOR,
  weeklyLossLimitMinor: WEEKLY_LOSS_LIMIT_MINOR,
  riskPerTradeMinor: RISK_PER_TRADE_MINOR,
  maxPositions: MAX_POSITIONS,
  equityPoints,
  asOf: DEMO_AS_OF,
};

export const dailyLossUsedMinor = Math.max(0, -todayPnl);
export const weeklyLossUsedMinor = Math.max(0, -weekPnl);
export const entriesBlockedByPositions = openPositions.length >= MAX_POSITIONS;

export const signals: Signal[] = [
  {
    id: "sg_01J9S1",
    symbol: "ETH-USD",
    exchange: "Coinbase",
    direction: "short",
    strategy: "liquidity_sweep_reversal",
    strategyLabel: "Liquidity sweep reversal",
    timeframe: "5m",
    entry: 3_042.1,
    stop: 3_062.4,
    takeProfits: [3_015, 2_995, 2_970],
    size: 0.55,
    score: 81,
    status: "executed",
    createdAt: "2026-11-29T12:16:00Z",
    expiresAt: "2026-11-29T12:46:00Z",
    netEdgeBps: 96,
    costBps: 62,
    dataStatus: "live",
    invalidation: "Close above 3,062.40 on the 5m candle",
    executedPositionId: "po_01J9B4",
  },
  {
    id: "sg_01J9S2",
    symbol: "SOL-USD",
    exchange: "Coinbase",
    direction: "long",
    strategy: "range_breakout_retest",
    strategyLabel: "Range breakout retest",
    timeframe: "5m",
    entry: 142.85,
    stop: 140.9,
    takeProfits: [144.2, 145.8, 147.5],
    size: 12,
    score: 72,
    status: "executed",
    createdAt: "2026-11-29T12:32:00Z",
    expiresAt: "2026-11-29T13:02:00Z",
    netEdgeBps: 74,
    costBps: 58,
    dataStatus: "live",
    invalidation: "Close below 140.90 on the 5m candle",
    executedPositionId: "po_01J9C7",
  },
  {
    id: "sg_01J9S3",
    symbol: "BTC-USD",
    exchange: "Coinbase",
    direction: "long",
    strategy: "ema_pullback",
    strategyLabel: "EMA pullback",
    timeframe: "15m",
    entry: 58_760,
    stop: 58_420,
    takeProfits: [59_180, 59_540, 59_900],
    size: 0.065,
    score: 86,
    status: "active",
    createdAt: "2026-11-29T12:52:00Z",
    expiresAt: "2026-11-29T13:37:00Z",
    netEdgeBps: 118,
    costBps: 64,
    dataStatus: "live",
    invalidation: "Close below 58,420 on the 15m candle",
  },
  {
    id: "sg_01J9S4",
    symbol: "LINK-USD",
    exchange: "Kraken",
    direction: "short",
    strategy: "liquidity_sweep_reversal",
    strategyLabel: "Liquidity sweep reversal",
    timeframe: "15m",
    entry: 14.62,
    stop: 14.81,
    takeProfits: [14.42, 14.24, 14.05],
    size: 128,
    score: 74,
    status: "active",
    createdAt: "2026-11-29T12:44:00Z",
    expiresAt: "2026-11-29T13:29:00Z",
    netEdgeBps: 81,
    costBps: 55,
    dataStatus: "live",
    invalidation: "Close above 14.81 on the 15m candle",
  },
  {
    id: "sg_01J9S5",
    symbol: "AVAX-USD",
    exchange: "Kraken",
    direction: "long",
    strategy: "vwap_mean_reversion",
    strategyLabel: "VWAP mean reversion",
    timeframe: "5m",
    entry: 38.42,
    stop: 38.05,
    takeProfits: [38.72, 38.98, 39.24],
    size: 62,
    score: 69,
    status: "active",
    createdAt: "2026-11-29T12:58:00Z",
    expiresAt: "2026-11-29T13:13:00Z",
    netEdgeBps: 41,
    costBps: 54,
    dataStatus: "live",
    invalidation: "Close below 38.05 on the 5m candle",
  },
  {
    id: "sg_01J9S6",
    symbol: "XRP-USD",
    exchange: "Coinbase",
    direction: "long",
    strategy: "range_breakout_retest",
    strategyLabel: "Range breakout retest",
    timeframe: "3m",
    entry: 2.184,
    stop: 2.162,
    takeProfits: [2.203, 2.221, 2.24],
    size: 1_050,
    score: 66,
    status: "expired",
    createdAt: "2026-11-29T11:40:00Z",
    expiresAt: "2026-11-29T11:49:00Z",
    netEdgeBps: 36,
    costBps: 57,
    dataStatus: "delayed",
    invalidation: "Close below 2.1620 on the 3m candle",
  },
  {
    id: "sg_01J9S7",
    symbol: "DOGE-USD",
    exchange: "Kraken",
    direction: "long",
    strategy: "ema_pullback",
    strategyLabel: "EMA pullback",
    timeframe: "5m",
    entry: 0.1842,
    stop: 0.1815,
    takeProfits: [0.1868, 0.1892, 0.1916],
    size: 8_400,
    score: 63,
    status: "invalidated",
    createdAt: "2026-11-29T10:12:00Z",
    expiresAt: "2026-11-29T10:42:00Z",
    netEdgeBps: 29,
    costBps: 61,
    dataStatus: "live",
    invalidation: "Close below 0.1815 — stop triggered",
  },
  {
    id: "sg_01J9S8",
    symbol: "ADA-USD",
    exchange: "Coinbase",
    direction: "short",
    strategy: "vwap_mean_reversion",
    strategyLabel: "VWAP mean reversion",
    timeframe: "15m",
    entry: 0.9204,
    stop: 0.9318,
    takeProfits: [0.9096, 0.8988, 0.888],
    size: 1_420,
    score: 61,
    status: "expired",
    createdAt: "2026-11-28T19:20:00Z",
    expiresAt: "2026-11-28T20:05:00Z",
    netEdgeBps: 22,
    costBps: 59,
    dataStatus: "live",
    invalidation: "Close above 0.9318 on the 15m candle",
  },
];

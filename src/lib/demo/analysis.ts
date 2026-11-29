import type { Direction } from "./provenance";

export interface IndicatorRow {
  key: string;
  label: string;
  value: string;
  state: "bullish" | "bearish" | "neutral" | "insufficient";
  note: string;
  warmup: string;
}

export interface StructureItem {
  label: string;
  value: string;
  tone: "bullish" | "bearish" | "neutral" | "info";
  detail: string;
}

export interface LevelZone {
  kind: "support" | "resistance";
  price: number;
  strength: "strong" | "moderate" | "weak";
  touches: number;
  note: string;
}

export interface DemoSetup {
  id: string;
  direction: Direction;
  strategy: string;
  strategyLabel: string;
  entry: number;
  stop: number;
  takeProfits: Array<{ label: string; price: number; rr: number; sizePct: number }>;
  size: number;
  score: number;
  scoreComponents: Array<{ label: string; value: number; max: number }>;
  netEdgeBps: number;
  costBps: number;
  expiresAt: string;
  invalidation: string;
  evidence: string[];
}

export interface DemoAiExplanation {
  source: "llm" | "fallback";
  model: string;
  promptVersion: string;
  summary: string;
  thesis: string;
  evidence: Array<{ claim: string; ref: string; value: string }>;
  risks: string[];
  invalidation: string;
  confidence: "low" | "medium" | "high";
  latencyMs: number;
  tokens: number;
}

export interface DemoAnalysis {
  symbol: string;
  name: string;
  timeframe: string;
  referencePrice: number;
  decision: "long_setup" | "short_setup" | "no_trade";
  indicators: IndicatorRow[];
  structure: StructureItem[];
  levels: LevelZone[];
  setup: DemoSetup | null;
  ai: DemoAiExplanation | null;
  noTradeReasons: Array<{ code: string; detail: string }>;
  asOf: string;
  dataSnapshotHash: string;
  engineVersion: string;
  indicatorSetVersion: string;
}

const NAMES: Record<string, string> = {
  "BTC-USD": "Bitcoin",
  "ETH-USD": "Ethereum",
  "SOL-USD": "Solana",
  "XRP-USD": "XRP",
  "DOGE-USD": "Dogecoin",
  "ADA-USD": "Cardano",
  "LINK-USD": "Chainlink",
  "AVAX-USD": "Avalanche",
  "DOT-USD": "Polkadot",
  "NEAR-USD": "NEAR",
};

const REFERENCE: Record<string, number> = {
  "BTC-USD": 58_812.4,
  "ETH-USD": 3_028.55,
  "SOL-USD": 142.05,
  "XRP-USD": 2.191,
  "DOGE-USD": 0.1802,
  "ADA-USD": 0.9176,
  "LINK-USD": 14.62,
  "AVAX-USD": 38.42,
  "DOT-USD": 7.418,
  "NEAR-USD": 5.182,
};

export const CHART_SYMBOLS = Object.keys(REFERENCE);

export function symbolName(symbol: string): string {
  return NAMES[symbol] ?? symbol.split("-")[0];
}

function round(value: number): number {
  if (value >= 1000) return Math.round(value * 100) / 100;
  if (value >= 1) return Math.round(value * 10_000) / 10_000;
  return Math.round(value * 1_000_000) / 1_000_000;
}

const INDICATORS: IndicatorRow[] = [
  { key: "ema", label: "EMA 9 / 21 / 50", value: "58,796 / 58,704 / 58,412", state: "bullish", note: "Price above all three; 9 > 21 > 50 stack intact", warmup: "200 bars" },
  { key: "vwap", label: "Session VWAP", value: "58,641.20", state: "bullish", note: "Price holding 0.29% above VWAP", warmup: "session" },
  { key: "rsi", label: "RSI 14", value: "61.4", state: "bullish", note: "Rising, below overbought 70", warmup: "35 bars" },
  { key: "macd", label: "MACD 12/26/9", value: "42.8 / 31.2 / +11.6", state: "bullish", note: "Histogram expanding for 3 bars", warmup: "35 bars" },
  { key: "atr", label: "ATR 14 (5m)", value: "118.40", state: "neutral", note: "Percentile 58 — normal expansion", warmup: "100 bars" },
  { key: "bb", label: "Bollinger 20/2", value: "58,120 – 59,240", state: "neutral", note: "Width percentile 46 — not extended", warmup: "100 bars" },
  { key: "volume", label: "Relative volume", value: "1.34×", state: "bullish", note: "Above 20-bar average on the trigger bar", warmup: "20 bars" },
  { key: "stoch", label: "Stochastic 14/3", value: "72.6 / 64.1", state: "neutral", note: "Crossed up, approaching overbought", warmup: "35 bars" },
];

const STRUCTURE: StructureItem[] = [
  { label: "Trend (15m)", value: "Higher highs / higher lows", tone: "bullish", detail: "3 consecutive HH/HL pairs since 09:15 UTC" },
  { label: "Break of structure", value: "Confirmed 12:35 UTC", tone: "bullish", detail: "Close 58,742 above swing high 58,690 (candle #184)" },
  { label: "Change of character", value: "None in window", tone: "neutral", detail: "No counter-trend break on the 15m series" },
  { label: "Range state", value: "Expansion", tone: "info", detail: "Bollinger width 0.94% vs 20-bar median 0.61%" },
  { label: "Liquidity sweep", value: "Buy-side sweep 12:20 UTC", tone: "bearish", detail: "Wick 58,905 then close 58,690 — liquidity taken above" },
  { label: "Session", value: "London / NY overlap", tone: "info", detail: "Highest liquidity window for USD pairs" },
];

const LEVELS: LevelZone[] = [
  { kind: "resistance", price: 59_180, strength: "strong", touches: 4, note: "Prior swing high + 0.5 ATR confluence" },
  { kind: "resistance", price: 59_540, strength: "moderate", touches: 2, note: "Range extreme from 27 Nov" },
  { kind: "support", price: 58_420, strength: "strong", touches: 5, note: "Swing low + EMA50 confluence" },
  { kind: "support", price: 58_180, strength: "moderate", touches: 3, note: "Structural invalidation below" },
];

const SETUP: DemoSetup = {
  id: "st_01J9S3",
  direction: "long",
  strategy: "ema_pullback",
  strategyLabel: "EMA pullback",
  entry: 58_760,
  stop: 58_420,
  takeProfits: [
    { label: "TP1", price: 59_180, rr: 1.24, sizePct: 50 },
    { label: "TP2", price: 59_540, rr: 2.29, sizePct: 30 },
    { label: "TP3", price: 59_900, rr: 3.35, sizePct: 20 },
  ],
  size: 0.065,
  score: 86,
  scoreComponents: [
    { label: "Trend alignment", value: 19, max: 20 },
    { label: "Structure quality", value: 18, max: 20 },
    { label: "Momentum", value: 13, max: 15 },
    { label: "Volume confirmation", value: 13, max: 15 },
    { label: "Volatility fit", value: 8, max: 10 },
    { label: "Cost efficiency", value: 8, max: 10 },
    { label: "Data quality", value: 7, max: 10 },
  ],
  netEdgeBps: 118,
  costBps: 64,
  expiresAt: "2026-11-29T13:37:00Z",
  invalidation: "Close below 58,420 on the 15m candle",
  evidence: [
    "Price reclaimed EMA21 at 58,704 and held on two consecutive 5m closes",
    "Break of structure at 12:35 UTC above swing high 58,690 with 1.34× relative volume",
    "RSI 61.4 rising from 48.2 — momentum improving without overbought conditions",
    "Session VWAP 58,641 acting as dynamic support",
  ],
};

const AI: DemoAiExplanation = {
  source: "llm",
  model: "openrouter/anthropic/claude-3.5-sonnet",
  promptVersion: "explain-v1.2",
  summary:
    "Long BTC-USD on a trend-aligned EMA21 pullback after a confirmed break of structure, with the stop below the 58,420 swing low.",
  thesis:
    "The 15m series is in a clean higher-high/higher-low sequence and the 12:35 UTC close above 58,690 confirmed continuation. Price has since pulled back into the EMA21 band without breaking the 58,420 swing low, and the reclaim happened on above-average volume. RSI at 61.4 and an expanding MACD histogram support continuation without signalling exhaustion. The entry at 58,760 sits just above the reclaim, giving a defined 340-point risk to the structural stop. At the configured fee and spread assumptions the net edge to TP2 is 118 bps, which clears the 20 bps buffer.",
  evidence: [
    { claim: "Break of structure confirmed", ref: "structure", value: "close 58,742 > swing high 58,690 (12:35 UTC)" },
    { claim: "Momentum improving, not overbought", ref: "indicator", value: "RSI 61.4, MACD histogram +11.6" },
    { claim: "Volume confirmation on trigger", ref: "indicator", value: "relative volume 1.34×" },
    { claim: "Net edge clears costs", ref: "cost", value: "118 bps net vs 64 bps cost" },
  ],
  risks: [
    "Buy-side liquidity was swept at 12:20 UTC — a failed reclaim would trap late longs",
    "Resistance at 59,180 has four prior touches and may cap TP1",
    "Fee drag on Coinbase taker fills is 60 bps per side; a partial fill reduces the edge",
  ],
  invalidation: "Any 15m close below 58,420 invalidates the structure and the setup.",
  confidence: "medium",
  latencyMs: 1_840,
  tokens: 1_246,
};

function genericAnalysis(symbol: string, timeframe: string): DemoAnalysis {
  const price = REFERENCE[symbol] ?? 100;
  const isEven = symbol.charCodeAt(0) % 2 === 0;
  const direction: Direction = isEven ? "long" : "short";
  const risk = price * 0.006;
  const entry = price;
  const stop = direction === "long" ? entry - risk : entry + risk;
  const tps =
    direction === "long"
      ? [entry + risk * 1.2, entry + risk * 2.1, entry + risk * 3.0]
      : [entry - risk * 1.2, entry - risk * 2.1, entry - risk * 3.0];

  return {
    symbol,
    name: symbolName(symbol),
    timeframe,
    referencePrice: price,
    decision: direction === "long" ? "long_setup" : "short_setup",
    indicators: INDICATORS,
    structure: STRUCTURE,
    levels: LEVELS.map((level) => ({ ...level, price: round(level.price * (price / 58_812.4)) })),
    setup: {
      ...SETUP,
      id: `st_${symbol.replace("-", "")}`,
      direction,
      entry: round(entry),
      stop: round(stop),
      takeProfits: SETUP.takeProfits.map((tp, index) => ({
        ...tp,
        price: round(tps[index]),
      })),
      score: 71,
      scoreComponents: [
        { label: "Trend alignment", value: 15, max: 20 },
        { label: "Structure quality", value: 14, max: 20 },
        { label: "Momentum", value: 11, max: 15 },
        { label: "Volume confirmation", value: 10, max: 15 },
        { label: "Volatility fit", value: 7, max: 10 },
        { label: "Cost efficiency", value: 7, max: 10 },
        { label: "Data quality", value: 7, max: 10 },
      ],
      size: Math.round((2_500 / ((risk * 92.9446) || 1)) * 10_000) / 10_000,
      netEdgeBps: 52,
      costBps: 60,
      evidence: [
        `Structure ${direction === "long" ? "higher lows" : "lower highs"} intact on the ${timeframe} series`,
        "Momentum aligned with the directional bias",
        "Net edge remains above the configured cost buffer",
      ],
    },
    ai: {
      ...AI,
      source: "fallback",
      model: "deterministic-template",
      summary: `${symbol} ${direction} setup generated from deterministic rules; AI narration unavailable in this sample view.`,
      thesis:
        "This panel is rendered from the deterministic fallback template because the sample dataset does not include a model-generated explanation for this symbol. In production the AI service would narrate the frozen context and every number would be cross-checked against it.",
      evidence: [
        { claim: "Setup generated by strategy rules", ref: "strategy", value: `${SETUP.strategyLabel} on ${timeframe}` },
        { claim: "Cost model applied", ref: "cost", value: "60 bps taker fee, 2 bps slippage" },
      ],
      confidence: "low",
      latencyMs: 0,
      tokens: 0,
    },
    noTradeReasons: [],
    asOf: "2026-11-29T13:02:00Z",
    dataSnapshotHash: `sha256:${symbol.toLowerCase().replace("-", "")}9f2c41ab`,
    engineVersion: "0.2.0",
    indicatorSetVersion: "1.0.0",
  };
}

export function getDemoAnalysis(symbol: string, timeframe = "15m"): DemoAnalysis {
  if (symbol === "BTC-USD") {
    return {
      symbol,
      name: "Bitcoin",
      timeframe,
      referencePrice: REFERENCE["BTC-USD"],
      decision: "long_setup",
      indicators: INDICATORS,
      structure: STRUCTURE,
      levels: LEVELS,
      setup: SETUP,
      ai: AI,
      noTradeReasons: [],
      asOf: "2026-11-29T13:02:00Z",
      dataSnapshotHash: "sha256:9f2c41ab77de",
      engineVersion: "0.2.0",
      indicatorSetVersion: "1.0.0",
    };
  }
  if (symbol === "ADA-USD") {
    return {
      ...genericAnalysis(symbol, timeframe),
      decision: "no_trade",
      setup: null,
      ai: null,
      noTradeReasons: [
        { code: "EDGE_BELOW_COSTS", detail: "expected 18 bps move to TP1 vs 59 bps round-trip cost" },
        { code: "SPREAD_TOO_WIDE", detail: "spread 1.8 bps within cap, but volatility too low" },
      ],
    };
  }
  return genericAnalysis(symbol, timeframe);
}

export const indicatorControls = [
  { key: "ema", label: "EMA 9/21/50", enabled: true },
  { key: "vwap", label: "Session VWAP", enabled: true },
  { key: "levels", label: "Support / resistance", enabled: true },
  { key: "plan", label: "Trade plan levels", enabled: true },
  { key: "volume", label: "Volume", enabled: true },
  { key: "bollinger", label: "Bollinger bands", enabled: false },
];

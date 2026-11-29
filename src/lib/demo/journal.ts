import { closedTrades } from "./account";

export interface JournalEntry {
  id: string;
  tradeId: string;
  symbol: string;
  direction: "long" | "short";
  closedAt: string;
  netMinor: number;
  r: number;
  strategy: string;
  emotion: "calm" | "confident" | "anxious" | "frustrated" | "neutral";
  ruleAdherence: 1 | 2 | 3 | 4 | 5;
  notes: string;
  mistakes: string[];
  tags: string[];
  screenshots: Array<{ name: string; caption: string }>;
}

const NOTES: Record<string, Omit<JournalEntry, "id" | "tradeId" | "symbol" | "direction" | "closedAt" | "netMinor" | "r" | "strategy">> = {
  tr_001: {
    emotion: "calm",
    ruleAdherence: 5,
    notes:
      "Waited for the 5m close above the EMA21 and the break of structure before entering. Took TP1 at 50% and trailed the rest. Textbook execution of the plan.",
    mistakes: [],
    tags: ["A+ execution", "trend continuation"],
    screenshots: [{ name: "btc-5m-2026-11-29-0705.png", caption: "Entry, stop and TP1 marked on the 5m chart" }],
  },
  tr_002: {
    emotion: "frustrated",
    ruleAdherence: 2,
    notes:
      "Entered before the VWAP reclaim was confirmed. The stop was correct but the entry was 0.4 ATR early, which turned a scratch into a full loss.",
    mistakes: ["Entered before confirmation", "Ignored the 3-bar wait rule"],
    tags: ["early entry", "mean reversion"],
    screenshots: [],
  },
  tr_003: {
    emotion: "confident",
    ruleAdherence: 4,
    notes:
      "Range breakout retest worked as expected. Slightly late on the retest entry, so the realised R was below the planned 1.4R.",
    mistakes: ["Entry 2 bars late on the retest"],
    tags: ["breakout", "retest"],
    screenshots: [{ name: "sol-15m-2026-11-29-1044.png", caption: "Retest hold at 140.20" }],
  },
  tr_005: {
    emotion: "anxious",
    ruleAdherence: 3,
    notes:
      "Short into a strong uptrend because the sweep looked convincing. Structure was against the position from the start. Should have skipped: trend filter was not aligned.",
    mistakes: ["Traded against the higher-timeframe trend", "Position felt uncomfortable immediately"],
    tags: ["counter-trend", "lesson"],
    screenshots: [],
  },
  tr_006: {
    emotion: "confident",
    ruleAdherence: 5,
    notes:
      "Best trade of the week. Breakout with volume expansion, entry on the retest, partials into the measured move. Plan followed exactly.",
    mistakes: [],
    tags: ["breakout", "A+ execution"],
    screenshots: [{ name: "avax-15m-2026-11-27-1812.png", caption: "Measured move target hit" }],
  },
  tr_008: {
    emotion: "neutral",
    ruleAdherence: 4,
    notes:
      "Stop taken cleanly. The setup was valid but the volatility regime shifted after entry. No rule broken; this is an acceptable loss.",
    mistakes: [],
    tags: ["valid loss"],
    screenshots: [],
  },
  tr_010: {
    emotion: "frustrated",
    ruleAdherence: 2,
    notes:
      "Moved the stop twice to avoid being taken out, then took a bigger loss than planned. This is the exact behaviour the journal exists to catch.",
    mistakes: ["Moved stop away from entry", "Revenge-traded the next signal"],
    tags: ["stop moved", "discipline"],
    screenshots: [],
  },
  tr_015: {
    emotion: "calm",
    ruleAdherence: 5,
    notes:
      "Liquidity sweep reversal at the session high. Waited for the reclaim close, entered on the retest, took all three targets. Model trade for this strategy.",
    mistakes: [],
    tags: ["liquidity sweep", "A+ execution"],
    screenshots: [{ name: "eth-5m-2026-11-18-0922.png", caption: "Sweep and reclaim sequence" }],
  },
};

export const journalEntries: JournalEntry[] = closedTrades
  .filter((trade) => NOTES[trade.id])
  .map((trade) => ({
    id: `jn_${trade.id}`,
    tradeId: trade.id,
    symbol: trade.symbol,
    direction: trade.direction,
    closedAt: trade.closedAt,
    netMinor: trade.netMinor,
    r: trade.r,
    strategy: trade.strategy,
    ...NOTES[trade.id],
  }))
  .sort((a, b) => (a.closedAt < b.closedAt ? 1 : -1));

export interface StrategyPerformance {
  key: string;
  label: string;
  trades: number;
  wins: number;
  winRate: number;
  netMinor: number;
  avgR: number;
}

const STRATEGY_LABELS: Record<string, string> = {
  ema_pullback: "EMA pullback",
  vwap_mean_reversion: "VWAP mean reversion",
  range_breakout_retest: "Range breakout retest",
  liquidity_sweep_reversal: "Liquidity sweep reversal",
};

export const strategyPerformance: StrategyPerformance[] = Object.keys(STRATEGY_LABELS)
  .map((key) => {
    const trades = closedTrades.filter((trade) => trade.strategy === key);
    const wins = trades.filter((trade) => trade.netMinor > 0);
    return {
      key,
      label: STRATEGY_LABELS[key],
      trades: trades.length,
      wins: wins.length,
      winRate: trades.length ? (wins.length / trades.length) * 100 : 0,
      netMinor: trades.reduce((sum, trade) => sum + trade.netMinor, 0),
      avgR: trades.length
        ? trades.reduce((sum, trade) => sum + trade.r, 0) / trades.length
        : 0,
    };
  })
  .sort((a, b) => b.netMinor - a.netMinor);

export const mistakeCounts = journalEntries
  .flatMap((entry) => entry.mistakes)
  .reduce<Record<string, number>>((acc, mistake) => {
    acc[mistake] = (acc[mistake] ?? 0) + 1;
    return acc;
  }, {});

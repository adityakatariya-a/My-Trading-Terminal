/**
 * Demo data provenance.
 *
 * Everything under `src/lib/demo` is SAMPLE data used to develop the interface
 * before the analysis/risk/paper engines exist. It is always labelled in the UI
 * and must never be presented as live market data or real account state.
 *
 * Market prices and candles on the analysis/dashboard pages come from the real
 * engine (Coinbase/Kraken) and are labelled separately with their own status.
 */

export const DEMO_AS_OF = "2026-11-29T13:05:00Z";

export const DEMO_NOTICE =
  "Sample account data for interface development. Not a live account.";

export const DEMO_MARKET_NOTE =
  "Prices and candles are live from the market-data engine; account, signals and trades are sample data.";

export type Origin = "demo" | "live" | "delayed" | "unavailable";

export const FX_USD_INR = 92.9446;

export type Direction = "long" | "short";

export type SignalStatus = "active" | "expired" | "invalidated" | "executed";

export type TradeStatus = "open" | "closed";

export function toInrMinor(usd: number): number {
  return Math.round(usd * FX_USD_INR * 100);
}

import type { Candle, CandleSeries } from "@/lib/engine/types";

/**
 * Derive a coarser candle series from finer candles.
 *
 * The providers expose no native 3-minute granularity (Coinbase rejects
 * `granularity=180`, Kraken rejects `interval=3`), so 3m is resampled from
 * closed 1m candles. The result is explicitly marked as derived so the UI never
 * presents it as a native provider series.
 */
export function resampleCandles(
  source: CandleSeries,
  targetSeconds: number,
  targetTimeframe: string,
): CandleSeries {
  const buckets = new Map<
    number,
    { open: number; high: number; low: number; close: number; volume: number; isFinal: boolean }
  >();

  for (const candle of source.candles) {
    const seconds = Math.floor(new Date(candle.open_time).getTime() / 1000);
    if (!Number.isFinite(seconds)) continue;
    const bucketStart = Math.floor(seconds / targetSeconds) * targetSeconds;
    const existing = buckets.get(bucketStart);
    if (!existing) {
      buckets.set(bucketStart, {
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
        volume: candle.volume,
        isFinal: candle.is_final,
      });
    } else {
      existing.high = Math.max(existing.high, candle.high);
      existing.low = Math.min(existing.low, candle.low);
      existing.close = candle.close;
      existing.volume += candle.volume;
      existing.isFinal = existing.isFinal && candle.is_final;
    }
  }

  const ordered = [...buckets.entries()].sort((a, b) => a[0] - b[0]);
  const candles: Candle[] = ordered.map(([start, value]) => ({
    open_time: new Date(start * 1000).toISOString(),
    open: value.open,
    high: value.high,
    low: value.low,
    close: value.close,
    volume: Math.round(value.volume * 1e8) / 1e8,
    is_final: value.isFinal,
  }));

  return {
    ...source,
    timeframe: targetTimeframe,
    timeframe_seconds: targetSeconds,
    candles,
    warnings: [
      ...source.warnings,
      `derived:${targetTimeframe} resampled from ${source.timeframe} candles`,
    ],
  };
}

export function candleSeconds(iso: string): number {
  return Math.floor(new Date(iso).getTime() / 1000);
}

"use client";

import * as React from "react";
import {
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  createChart,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";

import { cn } from "@/lib/utils";
import type { DemoSetup, LevelZone } from "@/lib/demo/analysis";

export interface ChartCandle {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

const COLORS = {
  bull: "#3ecf8e",
  bear: "#e5534b",
  info: "#5aa9e6",
  warn: "#e0b341",
  text: "#8b8f99",
  grid: "rgba(255,255,255,0.05)",
  border: "rgba(255,255,255,0.09)",
  ema9: "#e0b341",
  ema21: "#5aa9e6",
  ema50: "#a78bfa",
  vwap: "#c9ccd4",
};

type ToggleKey = "ema" | "vwap" | "levels" | "plan" | "volume" | "bollinger";

const DEFAULT_TOGGLES: Record<ToggleKey, boolean> = {
  ema: true,
  vwap: false,
  levels: true,
  plan: true,
  volume: true,
  bollinger: false,
};

function ema(values: number[], period: number): Array<number | null> {
  const k = 2 / (period + 1);
  const out: Array<number | null> = [];
  let prev: number | null = null;
  values.forEach((value, index) => {
    if (index < period - 1) {
      out.push(null);
      return;
    }
    if (prev === null) {
      const seed = values.slice(0, period).reduce((sum, item) => sum + item, 0) / period;
      prev = seed;
      out.push(seed);
      return;
    }
    prev = value * k + prev * (1 - k);
    out.push(prev);
  });
  return out;
}

function sessionVwap(candles: ChartCandle[]): Array<number | null> {
  const out: Array<number | null> = [];
  let day = "";
  let pv = 0;
  let vol = 0;
  for (const candle of candles) {
    const currentDay = new Date(candle.time * 1000).toISOString().slice(0, 10);
    if (currentDay !== day) {
      day = currentDay;
      pv = 0;
      vol = 0;
    }
    const typical = (candle.high + candle.low + candle.close) / 3;
    pv += typical * candle.volume;
    vol += candle.volume;
    out.push(vol > 0 ? pv / vol : null);
  }
  return out;
}

function bollinger(values: number[], period = 20, mult = 2) {
  const mid: Array<number | null> = [];
  const upper: Array<number | null> = [];
  const lower: Array<number | null> = [];
  values.forEach((_, index) => {
    if (index < period - 1) {
      mid.push(null);
      upper.push(null);
      lower.push(null);
      return;
    }
    const window = values.slice(index - period + 1, index + 1);
    const mean = window.reduce((sum, value) => sum + value, 0) / period;
    const variance = window.reduce((sum, value) => sum + (value - mean) ** 2, 0) / period;
    const sd = Math.sqrt(variance);
    mid.push(mean);
    upper.push(mean + mult * sd);
    lower.push(mean - mult * sd);
  });
  return { mid, upper, lower };
}

export function AnalysisChart({
  candles,
  levels,
  setup,
}: {
  candles: ChartCandle[];
  levels: LevelZone[];
  setup: DemoSetup | null;
}) {
  const containerRef = React.useRef<HTMLDivElement | null>(null);
  const [toggles, setToggles] = React.useState<Record<ToggleKey, boolean>>(DEFAULT_TOGGLES);

  React.useEffect(() => {
    const container = containerRef.current;
    if (!container || candles.length === 0) return;

    const chart: IChartApi = createChart(container, {
      width: container.clientWidth,
      height: 380,
      layout: {
        background: { color: "transparent" },
        textColor: COLORS.text,
        fontFamily: "var(--font-geist-mono), ui-monospace, monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: COLORS.grid },
        horzLines: { color: COLORS.grid },
      },
      rightPriceScale: { borderColor: COLORS.border },
      timeScale: { borderColor: COLORS.border, timeVisible: true, secondsVisible: false },
      crosshair: { mode: 0 },
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: COLORS.bull,
      downColor: COLORS.bear,
      borderUpColor: COLORS.bull,
      borderDownColor: COLORS.bear,
      wickUpColor: COLORS.bull,
      wickDownColor: COLORS.bear,
      priceLineColor: COLORS.border,
      priceLineStyle: 2,
    });
    candleSeries.setData(
      candles.map((candle) => ({
        time: candle.time as UTCTimestamp,
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
      })),
    );

    const priceLines: IPriceLine[] = [];

    if (toggles.volume) {
      const volumeSeries: ISeriesApi<"Histogram"> = chart.addSeries(HistogramSeries, {
        priceFormat: { type: "volume" },
        priceScaleId: "volume",
        color: "rgba(255,255,255,0.18)",
      });
      volumeSeries.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
      volumeSeries.setData(
        candles.map((candle) => ({
          time: candle.time as UTCTimestamp,
          value: candle.volume,
          color:
            candle.close >= candle.open
              ? "rgba(62,207,142,0.28)"
              : "rgba(229,83,75,0.28)",
        })),
      );
    }

    const closes = candles.map((candle) => candle.close);

    if (toggles.ema) {
      const seriesDefs: Array<{ period: number; color: string }> = [
        { period: 9, color: COLORS.ema9 },
        { period: 21, color: COLORS.ema21 },
        { period: 50, color: COLORS.ema50 },
      ];
      for (const def of seriesDefs) {
        const values = ema(closes, def.period);
        const series = chart.addSeries(LineSeries, {
          color: def.color,
          lineWidth: 1,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
        });
        series.setData(
          candles
            .map((candle, index) => ({ time: candle.time as UTCTimestamp, value: values[index] }))
            .filter((point): point is { time: UTCTimestamp; value: number } => point.value !== null),
        );
      }
    }

    if (toggles.vwap) {
      const values = sessionVwap(candles);
      const series = chart.addSeries(LineSeries, {
        color: COLORS.vwap,
        lineWidth: 1,
        lineStyle: 2,
        priceLineVisible: false,
        lastValueVisible: false,
        crosshairMarkerVisible: false,
      });
      series.setData(
        candles
          .map((candle, index) => ({ time: candle.time as UTCTimestamp, value: values[index] }))
          .filter((point): point is { time: UTCTimestamp; value: number } => point.value !== null),
      );
    }

    if (toggles.bollinger) {
      const { upper, lower } = bollinger(closes);
      for (const values of [upper, lower]) {
        const series = chart.addSeries(LineSeries, {
          color: "rgba(90,169,230,0.55)",
          lineWidth: 1,
          priceLineVisible: false,
          lastValueVisible: false,
          crosshairMarkerVisible: false,
        });
        series.setData(
          candles
            .map((candle, index) => ({ time: candle.time as UTCTimestamp, value: values[index] }))
            .filter((point): point is { time: UTCTimestamp; value: number } => point.value !== null),
        );
      }
    }

    if (toggles.levels) {
      for (const level of levels) {
        priceLines.push(
          candleSeries.createPriceLine({
            price: level.price,
            color: level.kind === "resistance" ? "rgba(229,83,75,0.55)" : "rgba(62,207,142,0.55)",
            lineWidth: 1,
            lineStyle: 3,
            axisLabelVisible: true,
            title: level.kind === "resistance" ? "R" : "S",
          }),
        );
      }
    }

    if (toggles.plan && setup) {
      priceLines.push(
        candleSeries.createPriceLine({
          price: setup.entry,
          color: COLORS.info,
          lineWidth: 1,
          lineStyle: 0,
          axisLabelVisible: true,
          title: "Entry",
        }),
        candleSeries.createPriceLine({
          price: setup.stop,
          color: COLORS.bear,
          lineWidth: 1,
          lineStyle: 0,
          axisLabelVisible: true,
          title: "Stop",
        }),
        ...setup.takeProfits.map((tp) =>
          candleSeries.createPriceLine({
            price: tp.price,
            color: COLORS.bull,
            lineWidth: 1,
            lineStyle: 2,
            axisLabelVisible: true,
            title: tp.label,
          }),
        ),
      );
    }

    chart.timeScale().fitContent();

    const observer = new ResizeObserver(() => {
      chart.applyOptions({ width: container.clientWidth });
    });
    observer.observe(container);

    return () => {
      observer.disconnect();
      priceLines.forEach((line) => candleSeries.removePriceLine(line));
      chart.remove();
    };
  }, [candles, levels, setup, toggles]);

  return (
    <div>
      <div className="flex flex-wrap items-center gap-1.5 border-b border-border px-4 py-2">
        {(
          [
            ["ema", "EMA 9/21/50"],
            ["vwap", "VWAP"],
            ["bollinger", "Bollinger"],
            ["levels", "S/R"],
            ["plan", "Plan"],
            ["volume", "Volume"],
          ] as Array<[ToggleKey, string]>
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            aria-pressed={toggles[key]}
            onClick={() => setToggles((current) => ({ ...current, [key]: !current[key] }))}
            className={cn(
              "rounded border px-1.5 py-0.5 font-mono text-[10px] transition-colors focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none",
              toggles[key]
                ? "border-primary/40 bg-primary/10 text-primary"
                : "border-border text-muted-foreground hover:text-foreground",
            )}
          >
            {label}
          </button>
        ))}
        <span className="ml-auto font-mono text-[10px] text-muted-foreground">
          {candles.length} bars
        </span>
      </div>
      {candles.length === 0 ? (
        <div className="grid h-[380px] place-items-center px-4 text-center">
          <p className="text-[12px] text-muted-foreground">
            No verified candles were returned, so no chart is drawn.
          </p>
        </div>
      ) : (
        <div ref={containerRef} className="w-full px-1 pb-1" />
      )}
    </div>
  );
}

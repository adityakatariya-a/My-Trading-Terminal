import Link from "next/link";
import {
  ArrowDownRight,
  ArrowUpRight,
  Bot,
  ChevronLeft,
  Clock,
  Layers,
  ShieldAlert,
  Target,
} from "lucide-react";

import { PageHeader, SectionTitle } from "@/components/layout/page-header";
import { AnalysisChart, type ChartCandle } from "@/components/analysis/analysis-chart";
import { DirectionBadge, ProvenanceBadge, ScorePill } from "@/components/data/provenance-badge";
import { EmptyState } from "@/components/data/empty-state";
import { MiniStat } from "@/components/data/metric-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { getCandles, getTicker } from "@/lib/engine/server";
import { candleSeconds, resampleCandles } from "@/lib/candles";
import { CHART_SYMBOLS, getDemoAnalysis } from "@/lib/demo/analysis";
import { FX_USD_INR } from "@/lib/demo/provenance";
import {
  formatDateTimeUtc,
  formatMoney,
  formatPercent,
  formatPrice,
} from "@/lib/format";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

const TIMEFRAMES = ["1m", "3m", "5m", "15m", "1h", "1d"] as const;
type Timeframe = (typeof TIMEFRAMES)[number];

function normalizeTimeframe(value: string | string[] | undefined): Timeframe {
  const raw = Array.isArray(value) ? value[0] : value;
  return (TIMEFRAMES as readonly string[]).includes(raw ?? "") ? (raw as Timeframe) : "15m";
}

const TF_SECONDS: Record<Timeframe, number> = {
  "1m": 60,
  "3m": 180,
  "5m": 300,
  "15m": 900,
  "1h": 3600,
  "1d": 86_400,
};

export default async function AnalysisPage({
  params,
  searchParams,
}: {
  params: Promise<{ symbol: string }>;
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>;
}) {
  const { symbol: rawSymbol } = await params;
  const symbol = decodeURIComponent(rawSymbol).toUpperCase();
  const timeframe = normalizeTimeframe((await searchParams).tf);

  const [tickerResult, candleResult] = await Promise.all([
    getTicker(symbol),
    timeframe === "3m"
      ? getCandles(symbol, "1m", 300)
      : getCandles(symbol, timeframe, 200),
  ]);

  const series =
    candleResult.ok && timeframe === "3m"
      ? resampleCandles(candleResult.data, TF_SECONDS["3m"], "3m")
      : candleResult.ok
        ? candleResult.data
        : null;

  const chartCandles: ChartCandle[] = (series?.candles ?? []).map((candle) => ({
    time: candleSeconds(candle.open_time),
    open: candle.open,
    high: candle.high,
    low: candle.low,
    close: candle.close,
    volume: candle.volume,
  }));

  const ticker = tickerResult.ok ? tickerResult.data : null;
  const analysis = getDemoAnalysis(symbol, timeframe);
  const isKnown = CHART_SYMBOLS.includes(symbol);
  const derived = series ? series.warnings.some((warning) => warning.startsWith("derived:")) : false;

  const lastClose = chartCandles.at(-1)?.close ?? analysis.referencePrice;
  const firstClose = chartCandles[0]?.open ?? lastClose;
  const changePct = firstClose === 0 ? 0 : ((lastClose - firstClose) / firstClose) * 100;
  const setup = analysis.setup;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
        <Link href="/analysis" className="inline-flex items-center gap-1 rounded hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none">
          <ChevronLeft className="size-3" /> Analysis
        </Link>
        <span className="text-muted-foreground/40">/</span>
        <span className="font-mono text-foreground">{symbol}</span>
      </div>

      <PageHeader
        title={`${analysis.name} · ${symbol}`}
        meta={
          <>
            {ticker ? (
              <ProvenanceBadge kind={ticker.data_status} />
            ) : (
              <ProvenanceBadge kind="unavailable" />
            )}
            <ProvenanceBadge kind="demo" label="SAMPLE ANALYSIS" />
          </>
        }
        description="Live candles from the market-data engine. Indicators, structure, AI narration and the trade plan below are sample data until the analysis engine lands — every number is labelled and cross-checked against the frozen context in production."
        actions={
          <Button asChild size="sm" variant="outline" className="h-8 text-xs">
            <Link href={`/signals`}>
              <Target className="size-3.5" /> Signals
            </Link>
          </Button>
        }
      />

      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border border-border bg-card px-4 py-2.5">
        <div className="flex items-baseline gap-2">
          <span className="font-mono text-xl font-semibold tnum">
            {ticker ? formatPrice(ticker.last) : formatPrice(lastClose)}
          </span>
          <span className={cn("inline-flex items-center gap-0.5 font-mono text-[12px]", changePct >= 0 ? "text-bull" : "text-bear")}>
            {changePct >= 0 ? <ArrowUpRight className="size-3.5" /> : <ArrowDownRight className="size-3.5" />}
            {formatPercent(changePct, { sign: true })} <span className="text-muted-foreground">window</span>
          </span>
        </div>
        {ticker ? (
          <>
            <span className="text-[11px] text-muted-foreground">
              Bid <span className="font-mono text-foreground">{formatPrice(ticker.bid)}</span>
            </span>
            <span className="text-[11px] text-muted-foreground">
              Ask <span className="font-mono text-foreground">{formatPrice(ticker.ask)}</span>
            </span>
            <span className="text-[11px] text-muted-foreground">
              Spread <span className={cn("font-mono", ticker.spread_bps > 5 ? "text-warn" : "text-foreground")}>{ticker.spread_bps.toFixed(2)} bps</span>
            </span>
            <span className="hidden text-[11px] text-muted-foreground sm:inline">{ticker.provider}</span>
          </>
        ) : (
          <span className="text-[11px] text-bear">No verified quote — price shown is the sample reference only.</span>
        )}
        <div className="ml-auto flex items-center gap-1">
          {TIMEFRAMES.map((tf) => (
            <Link
              key={tf}
              href={`/analysis/${symbol}?tf=${tf}`}
              aria-current={tf === timeframe ? "true" : undefined}
              className={cn(
                "rounded px-2 py-0.5 font-mono text-[11px] transition-colors focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none",
                tf === timeframe ? "bg-white/10 text-foreground" : "text-muted-foreground hover:text-foreground",
              )}
            >
              {tf}
            </Link>
          ))}
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <section className="rounded-lg border border-border bg-card">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
              <SectionTitle
                title="Price action"
                description={`${timeframe} candles${derived ? " · resampled from 1m (no native 3m feed)" : ""}`}
              />
              <div className="flex items-center gap-2">
                {derived ? <ProvenanceBadge kind="derived" /> : null}
                {series ? <ProvenanceBadge kind={series.data_status} /> : null}
                {series?.cached ? (
                  <Badge variant="outline" className="h-5 rounded border-border px-1.5 text-[10px] text-muted-foreground">cached</Badge>
                ) : null}
              </div>
            </div>
            {series && chartCandles.length > 0 ? (
              <AnalysisChart candles={chartCandles} levels={analysis.levels} setup={setup} />
            ) : (
              <div className="p-4">
                <EmptyState
                  icon={Layers}
                  title="Candles unavailable"
                  description={
                    candleResult.ok
                      ? "The engine returned no candles for this symbol and timeframe."
                      : `The engine could not supply candles (${candleResult.code}). No chart is fabricated.`
                  }
                />
              </div>
            )}
            <div className="border-t border-border px-4 py-2 text-[10px] text-muted-foreground">
              {series
                ? `${series.candles.length} bars from ${series.provider} · fetched ${formatDateTimeUtc(series.fetched_at)}${series.warnings.length ? ` · ${series.warnings.join("; ")}` : ""}`
                : "Engine candle feed unavailable."}
            </div>
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Indicators" description="Values the setup was evaluated against." />
            </div>
            <div className="grid gap-x-6 gap-y-0 px-4 py-1 sm:grid-cols-2">
              {analysis.indicators.map((indicator) => (
                <div key={indicator.key} className="flex items-start justify-between gap-3 border-b border-border/50 py-2 last:border-0 sm:[&:nth-last-child(2)]:border-0">
                  <div className="min-w-0">
                    <p className="text-[12px]">{indicator.label}</p>
                    <p className="text-[10px] text-muted-foreground">{indicator.note}</p>
                  </div>
                  <div className="text-right">
                    <p className="font-mono text-[12px]">{indicator.value}</p>
                    <p className={cn("text-[10px] capitalize", indicator.state === "bullish" ? "text-bull" : indicator.state === "bearish" ? "text-bear" : "text-muted-foreground")}>
                      {indicator.state}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <div className="grid gap-4 md:grid-cols-2">
            <section className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-4 py-3">
                <SectionTitle title="Market structure" description="Objective state, not opinion." />
              </div>
              <ul className="divide-y divide-border/60">
                {analysis.structure.map((item) => (
                  <li key={item.label} className="px-4 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[11px] text-muted-foreground">{item.label}</span>
                      <span className={cn("text-[11px] font-medium", item.tone === "bullish" ? "text-bull" : item.tone === "bearish" ? "text-bear" : item.tone === "info" ? "text-info" : "text-muted-foreground")}>
                        {item.value}
                      </span>
                    </div>
                    <p className="mt-0.5 text-[10px] text-muted-foreground/80">{item.detail}</p>
                  </li>
                ))}
              </ul>
            </section>

            <section className="rounded-lg border border-border bg-card">
              <div className="border-b border-border px-4 py-3">
                <SectionTitle title="Levels" description="Support and resistance with touch counts." />
              </div>
              <ul className="divide-y divide-border/60">
                {[...analysis.levels]
                  .sort((a, b) => b.price - a.price)
                  .map((level) => (
                    <li key={`${level.kind}-${level.price}`} className="flex items-center justify-between gap-2 px-4 py-2">
                      <div className="min-w-0">
                        <span className={cn("text-[10px] font-semibold uppercase tracking-wide", level.kind === "resistance" ? "text-bear" : "text-bull")}>
                          {level.kind}
                        </span>
                        <p className="text-[10px] text-muted-foreground">{level.note}</p>
                      </div>
                      <div className="text-right">
                        <p className="font-mono text-[12px]">{formatPrice(level.price)}</p>
                        <p className="text-[10px] capitalize text-muted-foreground">{level.strength} · {level.touches} touches</p>
                      </div>
                    </li>
                  ))}
              </ul>
            </section>
          </div>
        </div>

        <div className="space-y-4">
          <section className="rounded-lg border border-border bg-card">
            <div className="flex items-center justify-between border-b border-border px-4 py-3">
              <SectionTitle title="Trade plan" description={setup ? `${setup.strategyLabel} · ${timeframe}` : "No qualified setup"} />
              {setup ? <ScorePill score={setup.score} /> : null}
            </div>

            {setup ? (
              <div className="space-y-3 p-4">
                <div className="flex items-center gap-2">
                  <DirectionBadge direction={setup.direction} />
                  <span className="font-mono text-[11px] text-muted-foreground">
                    net edge {setup.netEdgeBps} bps · costs {setup.costBps} bps
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <MiniStat label="Entry" value={formatPrice(setup.entry)} />
                  <MiniStat label="Stop" value={formatPrice(setup.stop)} tone="bear" />
                  <MiniStat label="Size" value={String(setup.size)} />
                  <MiniStat label="Risk" value={formatMoney(Math.abs(setup.entry - setup.stop) * setup.size * FX_USD_INR * 100)} tone="bear" />
                </div>

                <div className="rounded-md border border-border">
                  {setup.takeProfits.map((tp) => (
                    <div key={tp.label} className="flex items-center justify-between border-b border-border/60 px-3 py-1.5 text-[11px] last:border-0">
                      <span className="font-mono text-muted-foreground">{tp.label} · {tp.sizePct}%</span>
                      <span className="font-mono text-bull/85">{formatPrice(tp.price)}</span>
                      <span className="font-mono">{tp.rr.toFixed(2)}R</span>
                    </div>
                  ))}
                </div>

                <div>
                  <p className="mb-1 text-[10px] uppercase tracking-[0.08em] text-muted-foreground">Score breakdown</p>
                  <div className="space-y-1">
                    {setup.scoreComponents.map((component) => (
                      <div key={component.label} className="flex items-center gap-2 text-[10px]">
                        <span className="w-32 shrink-0 truncate text-muted-foreground">{component.label}</span>
                        <div className="h-1 flex-1 overflow-hidden rounded-full bg-white/8">
                          <div className="h-full rounded-full bg-info" style={{ width: `${(component.value / component.max) * 100}%` }} />
                        </div>
                        <span className="w-10 text-right font-mono">{component.value}/{component.max}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex items-start gap-2 rounded-md border border-bear/25 bg-bear/8 px-3 py-2 text-[11px] text-bear">
                  <ShieldAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                  <span>{setup.invalidation}</span>
                </div>

                <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                  <span className="inline-flex items-center gap-1"><Clock className="size-3" aria-hidden /> expires {formatDateTimeUtc(setup.expiresAt)}</span>
                  <span className="font-mono">id {setup.id}</span>
                </div>

                <Button asChild size="sm" className="h-8 w-full text-xs">
                  <Link href="/signals">
                    <Target className="size-3.5" /> Open in signals
                  </Link>
                </Button>
              </div>
            ) : (
              <div className="p-4">
                <div className="rounded-md border border-warn/25 bg-warn/8 px-3 py-3">
                  <p className="flex items-center gap-1.5 text-[12px] font-medium text-warn">
                    <ShieldAlert className="size-3.5" aria-hidden /> NO TRADE
                  </p>
                  <p className="mt-1 text-[11px] text-muted-foreground">
                    No setup passed the quality and cost gates. Reasons are listed, not hidden.
                  </p>
                  <ul className="mt-2 space-y-1">
                    {analysis.noTradeReasons.map((reason) => (
                      <li key={reason.code} className="text-[10px]">
                        <span className="font-mono text-bear/90">{reason.code}</span>
                        <span className="text-muted-foreground"> — {reason.detail}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="flex items-center justify-between border-b border-border px-4 py-3">
              <SectionTitle title="AI explanation" description="Narration of the frozen context." />
              {analysis.ai ? (
                <Badge variant="outline" className={cn("h-5 rounded px-1.5 text-[10px]", analysis.ai.source === "llm" ? "border-info/30 bg-info/10 text-info" : "border-warn/30 bg-warn/10 text-warn")}>
                  {analysis.ai.source === "llm" ? "LLM" : "FALLBACK"}
                </Badge>
              ) : null}
            </div>
            {analysis.ai ? (
              <div className="space-y-3 p-4">
                <p className="text-[12px] leading-relaxed text-foreground">{analysis.ai.summary}</p>
                <p className="text-[11px] leading-relaxed text-muted-foreground">{analysis.ai.thesis}</p>
                <div>
                  <p className="mb-1 text-[10px] uppercase tracking-[0.08em] text-muted-foreground">Evidence</p>
                  <ul className="space-y-1">
                    {analysis.ai.evidence.map((item) => (
                      <li key={item.claim} className="text-[10px]">
                        <span className="text-foreground">{item.claim}</span>
                        <span className="text-muted-foreground"> · {item.value}</span>
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="mb-1 text-[10px] uppercase tracking-[0.08em] text-muted-foreground">Risks</p>
                  <ul className="space-y-1">
                    {analysis.ai.risks.map((risk) => (
                      <li key={risk} className="flex items-start gap-1.5 text-[10px] text-muted-foreground">
                        <span className="mt-1 size-1 shrink-0 rounded-full bg-warn" aria-hidden />
                        {risk}
                      </li>
                    ))}
                  </ul>
                </div>
                <div className="flex flex-wrap items-center gap-2 border-t border-border pt-2 text-[10px] text-muted-foreground">
                  <span className="inline-flex items-center gap-1"><Bot className="size-3" aria-hidden /> {analysis.ai.model}</span>
                  <span className="font-mono">{analysis.ai.promptVersion}</span>
                  <span className="ml-auto font-mono">{analysis.ai.latencyMs} ms · {analysis.ai.tokens} tok</span>
                </div>
              </div>
            ) : (
              <div className="p-4 text-[11px] text-muted-foreground">
                AI narration is not available for this symbol. No explanation is invented.
              </div>
            )}
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Snapshot" description="Deterministic context identifiers." />
            </div>
            <dl className="space-y-1.5 p-4 text-[10px]">
              <Row label="As of" value={formatDateTimeUtc(analysis.asOf)} />
              <Row label="Engine" value={analysis.engineVersion} />
              <Row label="Indicator set" value={analysis.indicatorSetVersion} />
              <Row label="Snapshot hash" value={analysis.dataSnapshotHash} mono />
              <Row label="Symbol" value={isKnown ? "configured" : "ad-hoc"} />
            </dl>
          </section>
        </div>
      </div>
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={cn("truncate", mono ? "font-mono" : "")}>{value}</dd>
    </div>
  );
}

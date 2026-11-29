import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CircleDollarSign,
  Percent,
  Radar,
  Scale,
  Target,
  TrendingDown,
  TrendingUp,
  Wallet,
} from "lucide-react";

import { PageHeader, SectionTitle } from "@/components/layout/page-header";
import { MetricCard, MiniStat } from "@/components/data/metric-card";
import { ProvenanceBadge, DirectionBadge, StatusBadge, ScorePill } from "@/components/data/provenance-badge";
import { Sparkline } from "@/components/data/sparkline";
import { EmptyState, InlineEmpty } from "@/components/data/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { getMarketOverview, getMarketStatus } from "@/lib/engine/server";
import type { ConnectionHealth, MarketQuote } from "@/lib/engine/types";
import {
  closedTrades,
  metrics,
  openPositions,
  positionOpenRiskInr,
  signals,
  unrealisedUsd,
} from "@/lib/demo/account";
import { DEMO_AS_OF, toInrMinor } from "@/lib/demo/provenance";
import { symbolName } from "@/lib/demo/analysis";
import {
  formatCompact,
  formatDateTimeUtc,
  formatMoney,
  formatPercent,
  formatPrice,
  formatR,
  formatSignedMoney,
} from "@/lib/format";

export const dynamic = "force-dynamic";

const OVERVIEW_SYMBOLS = [
  "BTC-USD",
  "ETH-USD",
  "SOL-USD",
  "XRP-USD",
  "DOGE-USD",
  "ADA-USD",
  "LINK-USD",
  "AVAX-USD",
];

export default async function OverviewPage() {
  const [overviewResult, statusResult] = await Promise.all([
    getMarketOverview(OVERVIEW_SYMBOLS),
    getMarketStatus(),
  ]);
  const overview = overviewResult.ok ? overviewResult.data : null;
  const quotes = overview?.quotes ?? [];
  const failed = overview?.unavailable ?? [];
  const connection = statusResult.ok ? statusResult.data.connections[0] : null;
  const activeSignals = signals.filter((signal) => signal.status === "active");

  const equityValues = [
    metrics.capitalMinor,
    ...metrics.equityPoints.map((point) => point.equityMinor),
    metrics.equityMinor,
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Overview"
        meta={
          <>
            <ProvenanceBadge kind="demo" label="SAMPLE ACCOUNT" />
            <Badge variant="outline" className="h-5 rounded border-border px-1.5 font-mono text-[10px] text-muted-foreground">
              AS OF {formatDateTimeUtc(DEMO_AS_OF)}
            </Badge>
          </>
        }
        description="Paper account, active signals and live market prices. Account figures are sample data until the risk and paper engines land."
        actions={
          <>
            <Button asChild size="sm" variant="outline" className="h-8 text-xs">
              <Link href="/scanner">
                <Radar className="size-3.5" /> Run scan
              </Link>
            </Button>
            <Button asChild size="sm" className="h-8 text-xs">
              <Link href="/analysis/BTC-USD">
                Open analysis <ArrowRight className="size-3.5" />
              </Link>
            </Button>
          </>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <MetricCard
          label="Account equity"
          value={formatMoney(metrics.equityMinor)}
          sub={`Capital ${formatMoney(metrics.capitalMinor)}`}
          icon={Wallet}
          hint={`${formatPercent((metrics.equityMinor / metrics.capitalMinor - 1) * 100, { sign: true })} since inception`}
        />
        <MetricCard
          label="Today's P&L"
          value={formatSignedMoney(metrics.todayPnlMinor)}
          sub={`${closedTrades.filter((trade) => trade.closedAt >= "2026-11-29").length} closed trades`}
          tone={metrics.todayPnlMinor >= 0 ? "bull" : "bear"}
          icon={metrics.todayPnlMinor >= 0 ? TrendingUp : TrendingDown}
        />
        <MetricCard
          label="Weekly P&L"
          value={formatSignedMoney(metrics.weekPnlMinor)}
          sub="Since 24 Nov 2026"
          tone={metrics.weekPnlMinor >= 0 ? "bull" : "bear"}
          icon={Activity}
        />
        <MetricCard
          label="Monthly P&L"
          value={formatSignedMoney(metrics.monthPnlMinor)}
          sub={`${metrics.trades} closed trades`}
          tone={metrics.monthPnlMinor >= 0 ? "bull" : "bear"}
          icon={CircleDollarSign}
        />
        <MetricCard
          label="Win rate"
          value={formatPercent(metrics.winRate, { decimals: 1 })}
          sub={`${metrics.wins}W / ${metrics.losses}L`}
          icon={Target}
          hint={`Expectancy ${formatR(metrics.expectancyR)}`}
        />
        <MetricCard
          label="Profit factor"
          value={metrics.profitFactor.toFixed(2)}
          sub={`Payoff ${metrics.payoff.toFixed(2)}`}
          icon={Scale}
          hint={`Max drawdown ${formatMoney(metrics.maxDrawdownMinor)}`}
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-4 xl:col-span-2">
          <section className="rounded-lg border border-border bg-card">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border px-4 py-3">
              <SectionTitle
                title="Market overview"
                description="Normalised quotes from the market-data engine. Every row shows its exchange, quote asset, source and freshness."
              />
              <div className="flex items-center gap-2">
                <ProvenanceBadge kind={connection?.connected ? "live" : "delayed"} />
                <span className="text-[10px] text-muted-foreground">
                  {quotes.length}/{OVERVIEW_SYMBOLS.length} symbols
                </span>
              </div>
            </div>

            {connection ? <StreamHealth connection={connection} /> : null}

            {quotes.length === 0 ? (
              <div className="p-4">
                <EmptyState
                  icon={Radar}
                  title="Market data unavailable"
                  description="No provider returned a valid quote. Prices are never fabricated, so nothing is shown."
                />
              </div>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow className="border-border hover:bg-transparent">
                    {["Asset", "Price", "24h", "24h volume", "Spread", "Source", "Status"].map((header) => (
                      <TableHead
                        key={header}
                        className={`h-9 px-4 text-[10px] font-medium uppercase tracking-[0.08em] text-muted-foreground ${
                          ["Price", "24h", "24h volume", "Spread"].includes(header) ? "text-right" : ""
                        }`}
                      >
                        {header}
                      </TableHead>
                    ))}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {quotes.map((quote) => (
                    <MarketRow key={quote.symbol} quote={quote} />
                  ))}
                </TableBody>
              </Table>
            )}

            <p className="border-t border-border px-4 py-2 text-[10px] text-muted-foreground">
              A REST poll is shown as DELAYED; only a streamed tick is LIVE. USDT pairs are labelled
              USDT and treated as a USD proxy — they are not USD pairs.
            </p>

            {failed.length > 0 ? (
              <p className="border-t border-border px-4 py-2 text-[11px] text-muted-foreground">
                Unavailable: {failed.map((item) => item.symbol).join(", ")} — no valid quote was
                returned, so these rows are omitted rather than filled with placeholder prices.
              </p>
            ) : null}
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border px-4 py-3">
              <SectionTitle
                title="Open paper trades"
                description="Unrealised P&L is marked to the last verified price."
              />
              <Button asChild variant="ghost" size="sm" className="h-7 text-[11px]">
                <Link href="/paper">
                  All positions <ArrowRight className="size-3" />
                </Link>
              </Button>
            </div>
            <Table>
              <TableHeader>
                <TableRow className="border-border hover:bg-transparent">
                  {["Asset", "Side", "Size", "Entry", "Mark", "R", "Unrealised"].map((header) => (
                    <TableHead
                      key={header}
                      className={`h-9 px-4 text-[10px] font-medium uppercase tracking-[0.08em] text-muted-foreground ${
                        ["Size", "Entry", "Mark", "R", "Unrealised"].includes(header) ? "text-right" : ""
                      }`}
                    >
                      {header}
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {openPositions.map((position) => {
                  const pnl = toInrMinor(unrealisedUsd(position));
                  const risk = Math.abs(position.entry - position.stop);
                  const r =
                    (position.direction === "long"
                      ? position.mark - position.entry
                      : position.entry - position.mark) / (risk || 1);
                  return (
                    <TableRow key={position.id} className="border-border/70 hover:bg-white/[0.03]">
                      <TableCell className="px-4 py-2.5">
                        <span className="font-mono text-[13px]">{position.symbol}</span>
                        <span className="ml-2 text-[10px] text-muted-foreground">
                          {position.strategy.replace(/_/g, " ")} · {position.timeframe}
                        </span>
                      </TableCell>
                      <TableCell className="px-4 py-2.5">
                        <DirectionBadge direction={position.direction} />
                      </TableCell>
                      <TableCell className="px-4 py-2.5 text-right font-mono text-[12px]">
                        {position.size}
                      </TableCell>
                      <TableCell className="px-4 py-2.5 text-right font-mono text-[12px] text-muted-foreground">
                        {formatPrice(position.entry)}
                      </TableCell>
                      <TableCell className="px-4 py-2.5 text-right font-mono text-[12px]">
                        {formatPrice(position.mark)}
                      </TableCell>
                      <TableCell className={`px-4 py-2.5 text-right font-mono text-[12px] ${r >= 0 ? "text-bull" : "text-bear"}`}>
                        {formatR(r)}
                      </TableCell>
                      <TableCell className={`px-4 py-2.5 text-right font-mono text-[12px] font-medium ${pnl >= 0 ? "text-bull" : "text-bear"}`}>
                        {formatSignedMoney(pnl)}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </section>
        </div>

        <div className="space-y-4">
          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle
                title="Active signals"
                description={`${activeSignals.length} actionable setups from the last scan.`}
                actions={
                  <Button asChild variant="ghost" size="sm" className="h-7 text-[11px]">
                    <Link href="/signals">
                      View all <ArrowRight className="size-3" />
                    </Link>
                  </Button>
                }
              />
            </div>
            {activeSignals.length === 0 ? (
              <InlineEmpty
                title="No active signals"
                description="The last scan produced no qualified setups. That is a valid outcome, not an error."
              />
            ) : (
              <ul className="divide-y divide-border/70">
                {activeSignals.map((signal) => (
                  <li key={signal.id}>
                    <Link
                      href={`/analysis/${signal.symbol}`}
                      className="block px-4 py-2.5 transition-colors hover:bg-white/[0.03] focus-visible:bg-white/[0.04] focus-visible:outline-none"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[13px] font-medium">{signal.symbol}</span>
                          <DirectionBadge direction={signal.direction} />
                        </div>
                        <ScorePill score={signal.score} />
                      </div>
                      <div className="mt-1 flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                        <span className="truncate">{signal.strategyLabel} · {signal.timeframe}</span>
                        <span className="font-mono">R:R {signal.takeProfits[1] && (Math.abs(signal.takeProfits[1] - signal.entry) / Math.abs(signal.entry - signal.stop)).toFixed(2)}</span>
                      </div>
                      <div className="mt-1.5 flex items-center gap-3 font-mono text-[11px]">
                        <span className="text-muted-foreground">E {formatPrice(signal.entry)}</span>
                        <span className="text-bear/80">SL {formatPrice(signal.stop)}</span>
                        <span className="text-bull/80">TP2 {formatPrice(signal.takeProfits[1])}</span>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Equity curve" description="Realised P&L, sample period." />
            </div>
            <div className="space-y-3 px-4 py-3">
              <div className="flex items-end justify-between gap-3">
                <div>
                  <p className="font-mono text-lg font-semibold tnum">
                    {formatMoney(metrics.equityMinor)}
                  </p>
                  <p className="text-[11px] text-bull">
                    {formatSignedMoney(metrics.equityMinor - metrics.capitalMinor)} ·{" "}
                    {formatPercent((metrics.equityMinor / metrics.capitalMinor - 1) * 100, { sign: true })}
                  </p>
                </div>
                <Sparkline values={equityValues} width={180} height={48} />
              </div>
              <div className="grid grid-cols-2 gap-2">
                <MiniStat label="Unrealised" value={formatSignedMoney(metrics.unrealisedMinor)} tone={metrics.unrealisedMinor >= 0 ? "bull" : "bear"} />
                <MiniStat label="Max drawdown" value={formatMoney(metrics.maxDrawdownMinor)} tone="bear" />
              </div>
            </div>
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Exposure & risk" description="Against configured limits." />
            </div>
            <div className="space-y-3 px-4 py-3">
              <Usage
                label="Portfolio exposure"
                value={formatMoney(metrics.exposureMinor)}
                pct={metrics.exposurePct}
                limitLabel={`${formatPercent(metrics.exposurePct, { decimals: 1 })} of capital`}
                tone={metrics.exposurePct > 85 ? "warn" : "info"}
              />
              <Usage
                label="Open risk at stops"
                value={formatMoney(metrics.openRiskMinor)}
                pct={metrics.openRiskPct}
                limitLabel={`${formatPercent(metrics.openRiskPct, { decimals: 2 })} of capital`}
                tone="bull"
              />
              <Usage
                label="Daily loss used"
                value={formatMoney(Math.max(0, -metrics.todayPnlMinor))}
                pct={(Math.max(0, -metrics.todayPnlMinor) / metrics.dailyLossLimitMinor) * 100}
                limitLabel={`limit ${formatMoney(metrics.dailyLossLimitMinor)}`}
                tone="bull"
              />
              <Usage
                label="Weekly loss used"
                value={formatMoney(Math.max(0, -metrics.weekPnlMinor))}
                pct={(Math.max(0, -metrics.weekPnlMinor) / metrics.weeklyLossLimitMinor) * 100}
                limitLabel={`limit ${formatMoney(metrics.weeklyLossLimitMinor)}`}
                tone="bull"
              />
              <p className="text-[10px] text-muted-foreground">
                Open risk at stops: {formatMoney(openPositions.reduce((sum, position) => sum + positionOpenRiskInr(position), 0))} across{" "}
                {openPositions.length} positions.
              </p>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
}

function MarketRow({ quote }: { quote: MarketQuote }) {
  const change = quote.change_24h_pct;
  return (
    <TableRow className="border-border/70 hover:bg-white/[0.03]">
      <TableCell className="px-4 py-2.5">
        <Link
          href={`/analysis/${quote.symbol}`}
          className="group flex items-center gap-2 rounded-sm focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none"
        >
          <span className="font-mono text-[13px] font-medium group-hover:text-primary">
            {quote.symbol}
          </span>
          <span className="text-[11px] text-muted-foreground">{symbolName(quote.symbol)}</span>
          <span className="rounded border border-border px-1 font-mono text-[9px] text-muted-foreground">
            {quote.quote_asset}
          </span>
        </Link>
      </TableCell>
      <TableCell className="px-4 py-2.5 text-right font-mono text-[13px]">
        {formatPrice(quote.last)}
      </TableCell>
      <TableCell
        className={`px-4 py-2.5 text-right font-mono text-[12px] ${
          change === null ? "text-muted-foreground" : change >= 0 ? "text-bull" : "text-bear"
        }`}
      >
        {change === null ? "—" : formatPercent(change, { sign: true })}
      </TableCell>
      <TableCell className="px-4 py-2.5 text-right font-mono text-[12px] text-muted-foreground">
        {quote.volume_24h !== null ? formatCompact(quote.volume_24h) : "—"}
      </TableCell>
      <TableCell className="px-4 py-2.5 text-right font-mono text-[12px] text-muted-foreground">
        {quote.spread_bps.toFixed(2)} bps
      </TableCell>
      <TableCell className="px-4 py-2.5">
        <span
          className="font-mono text-[11px] text-muted-foreground"
          title={`${quote.exchange} · ${quote.exchange_symbol} · fetched ${formatDateTimeUtc(quote.fetched_at)}`}
        >
          {quote.source}
        </span>
      </TableCell>
      <TableCell className="px-4 py-2.5">
        <ProvenanceBadge kind={quote.data_status} />
      </TableCell>
    </TableRow>
  );
}

function StreamHealth({ connection }: { connection: ConnectionHealth }) {
  const tone = connection.connected
    ? "border-bull/30 bg-bull/10 text-bull"
    : connection.status === "disabled"
      ? "border-white/12 bg-white/5 text-muted-foreground"
      : "border-warn/30 bg-warn/10 text-warn";
  const host = connection.url ? connection.url.replace(/^wss?:\/\//, "").split("/")[0] : "—";
  const age = connection.last_message_age_seconds;
  return (
    <div className={`flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-border px-4 py-2 text-[10px] ${tone}`}>
      <span className="font-mono font-semibold tracking-wide">
        {connection.provider.toUpperCase()} STREAM · {connection.status.toUpperCase()}
      </span>
      <span className="font-mono text-muted-foreground">{host}</span>
      <span className="text-muted-foreground">
        last message {age === null ? "—" : `${age.toFixed(1)}s ago`}
      </span>
      <span className="text-muted-foreground">
        {connection.messages} msgs · {connection.reconnects} reconnects · {connection.errors} errors
      </span>
      {connection.last_error ? (
        <span className="truncate text-bear/80" title={connection.last_error}>
          {connection.last_error}
        </span>
      ) : null}
    </div>
  );
}

function Usage({
  label,
  value,
  pct,
  limitLabel,
  tone,
}: {
  label: string;
  value: string;
  pct: number;
  limitLabel: string;
  tone: "bull" | "bear" | "info" | "warn";
}) {
  const barTone =
    tone === "bear" ? "bg-bear" : tone === "warn" ? "bg-warn" : tone === "info" ? "bg-info" : "bg-bull";
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2 text-[11px]">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-mono">{value}</span>
      </div>
      <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-white/8">
        <div className={`h-full rounded-full ${barTone}`} style={{ width: `${Math.min(100, pct)}%` }} />
      </div>
      <p className="mt-1 text-[10px] text-muted-foreground/70">{limitLabel}</p>
    </div>
  );
}

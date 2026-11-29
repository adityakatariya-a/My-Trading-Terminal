"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, BookOpen, ImageIcon, TriangleAlert } from "lucide-react";

import { PageHeader, SectionTitle } from "@/components/layout/page-header";
import { DataTable, type Column } from "@/components/data/data-table";
import { FilterSelect } from "@/components/data/table-controls";
import { DirectionBadge, ProvenanceBadge } from "@/components/data/provenance-badge";
import { InlineEmpty } from "@/components/data/empty-state";
import { MiniStat } from "@/components/data/metric-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { journalEntries, mistakeCounts, strategyPerformance, type JournalEntry, type StrategyPerformance } from "@/lib/demo/journal";
import { metrics } from "@/lib/demo/account";
import { DEMO_AS_OF } from "@/lib/demo/provenance";
import { formatDateUtc, formatDateTimeUtc, formatMoney, formatPercent, formatR, formatSignedMoney } from "@/lib/format";
import { cn } from "@/lib/utils";

const STRATEGY_OPTIONS = [
  { value: "all", label: "All strategies" },
  { value: "ema_pullback", label: "EMA pullback" },
  { value: "vwap_mean_reversion", label: "VWAP mean reversion" },
  { value: "range_breakout_retest", label: "Range breakout retest" },
  { value: "liquidity_sweep_reversal", label: "Liquidity sweep reversal" },
];

const EMOTION_TONE: Record<JournalEntry["emotion"], string> = {
  calm: "text-bull",
  confident: "text-bull",
  neutral: "text-muted-foreground",
  anxious: "text-warn",
  frustrated: "text-bear",
};

export function JournalWorkspace() {
  const [strategy, setStrategy] = React.useState("all");
  const [selectedId, setSelectedId] = React.useState<string | null>(journalEntries[0]?.id ?? null);

  const entries = React.useMemo(
    () => journalEntries.filter((entry) => strategy === "all" || entry.strategy === strategy),
    [strategy],
  );
  const selected = entries.find((entry) => entry.id === selectedId) ?? entries[0] ?? null;

  const mistakes = React.useMemo(
    () =>
      Object.entries(mistakeCounts).sort((a, b) => b[1] - a[1]),
    [],
  );

  const strategyColumns: Column<StrategyPerformance>[] = [
    { key: "label", header: "Strategy", sortable: true, sortValue: (row) => row.label, render: (row) => <span className="text-[12px]">{row.label}</span> },
    { key: "trades", header: "Trades", align: "right", sortable: true, sortValue: (row) => row.trades, render: (row) => <span className="font-mono text-[12px]">{row.trades}</span> },
    { key: "winRate", header: "Win rate", align: "right", sortable: true, sortValue: (row) => row.winRate, render: (row) => <span className="font-mono text-[12px]">{formatPercent(row.winRate, { decimals: 0 })}</span> },
    { key: "avgR", header: "Avg R", align: "right", sortable: true, sortValue: (row) => row.avgR, render: (row) => <span className={cn("font-mono text-[12px]", row.avgR >= 0 ? "text-bull" : "text-bear")}>{formatR(row.avgR)}</span> },
    {
      key: "net",
      header: "Net P&L",
      align: "right",
      sortable: true,
      sortValue: (row) => row.netMinor,
      render: (row) => <span className={cn("font-mono text-[12px] font-medium", row.netMinor >= 0 ? "text-bull" : "text-bear")}>{formatSignedMoney(row.netMinor)}</span>,
    },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Trading journal"
        meta={
          <>
            <ProvenanceBadge kind="demo" label="SAMPLE JOURNAL" />
            <Badge variant="outline" className="h-5 rounded border-border px-1.5 font-mono text-[10px] text-muted-foreground">
              AS OF {formatDateTimeUtc(DEMO_AS_OF)}
            </Badge>
          </>
        }
        description="Post-trade review: what was executed, whether the plan was followed, and which mistakes repeat. The journal is the feedback loop for the strategy, not a scoreboard for P&L."
        actions={
          <Button asChild size="sm" variant="outline" className="h-8 text-xs">
            <Link href="/paper">
              Paper book <ArrowUpRight className="size-3.5" />
            </Link>
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
        <MiniStat label="Trades logged" value={String(journalEntries.length)} />
        <MiniStat label="Win rate" value={formatPercent(metrics.winRate, { decimals: 1 })} />
        <MiniStat label="Expectancy" value={formatR(metrics.expectancyR)} tone={metrics.expectancyR >= 0 ? "bull" : "bear"} />
        <MiniStat label="Avg win" value={formatR(metrics.avgWinR)} tone="bull" />
        <MiniStat label="Avg loss" value={formatR(metrics.avgLossR)} tone="bear" />
        <MiniStat label="Rule breaks" value={String(journalEntries.reduce((sum, entry) => sum + entry.mistakes.length, 0))} tone="warn" />
      </div>

      <div className="grid gap-4 xl:grid-cols-5">
        <section className="rounded-lg border border-border bg-card xl:col-span-3">
          <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
            <SectionTitle title="Trade reviews" description={`${entries.length} entries`} />
            <div className="ml-auto">
              <FilterSelect value={strategy} onChange={setStrategy} options={STRATEGY_OPTIONS} label="Strategy" />
            </div>
          </div>
          {entries.length === 0 ? (
            <div className="p-4">
              <InlineEmpty title="No journal entries" description="No reviews match this strategy filter." />
            </div>
          ) : (
            <div className="grid gap-0 md:grid-cols-2">
              <ul className="max-h-[32rem] divide-y divide-border/70 overflow-y-auto border-b border-border md:border-r md:border-b-0">
                {entries.map((entry) => {
                  const active = selected?.id === entry.id;
                  return (
                    <li key={entry.id}>
                      <button
                        type="button"
                        onClick={() => setSelectedId(entry.id)}
                        className={cn(
                          "flex w-full flex-col gap-1 px-4 py-2.5 text-left transition-colors focus-visible:bg-white/[0.04] focus-visible:outline-none",
                          active ? "bg-white/[0.04]" : "hover:bg-white/[0.03]",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="flex items-center gap-2">
                            <span className="font-mono text-[12px] font-medium">{entry.symbol}</span>
                            <DirectionBadge direction={entry.direction} />
                          </span>
                          <span className={cn("font-mono text-[11px] font-medium", entry.netMinor >= 0 ? "text-bull" : "text-bear")}>
                            {formatR(entry.r)}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2 text-[10px] text-muted-foreground">
                          <span>{formatDateUtc(entry.closedAt)} · {entry.strategy.replace(/_/g, " ")}</span>
                          <span className={EMOTION_TONE[entry.emotion]}>{entry.emotion}</span>
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>

              <div className="p-4">
                {selected ? <EntryDetail entry={selected} /> : null}
              </div>
            </div>
          )}
        </section>

        <div className="space-y-4 xl:col-span-2">
          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Strategy performance" description="Realised, sample period." />
            </div>
            <DataTable
              columns={strategyColumns}
              rows={strategyPerformance}
              getRowKey={(row) => row.key}
              initialSort={{ key: "net", direction: "desc" }}
              dense
            />
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Recurring mistakes" description="Aggregated from all reviews." />
            </div>
            <ul className="divide-y divide-border/70">
              {mistakes.map(([mistake, count]) => (
                <li key={mistake} className="flex items-center justify-between gap-2 px-4 py-2 text-[12px]">
                  <span className="inline-flex items-center gap-2 text-muted-foreground">
                    <TriangleAlert className="size-3 text-warn" aria-hidden />
                    {mistake}
                  </span>
                  <span className="font-mono">{count}×</span>
                </li>
              ))}
              {mistakes.length === 0 ? (
                <li className="px-4 py-6 text-center text-[12px] text-muted-foreground">No mistakes recorded.</li>
              ) : null}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}

function EntryDetail({ entry }: { entry: JournalEntry }) {
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-sm font-semibold">{entry.symbol}</span>
        <DirectionBadge direction={entry.direction} />
        <span className={cn("font-mono text-[12px] font-medium", entry.netMinor >= 0 ? "text-bull" : "text-bear")}>
          {formatSignedMoney(entry.netMinor)} · {formatR(entry.r)}
        </span>
      </div>

      <div className="flex flex-wrap gap-1.5">
        <Badge variant="outline" className="h-5 rounded border-border px-1.5 text-[10px] capitalize text-muted-foreground">
          {entry.emotion}
        </Badge>
        <Badge variant="outline" className="h-5 rounded border-border px-1.5 text-[10px] text-muted-foreground">
          Rules {entry.ruleAdherence}/5
        </Badge>
        <Badge variant="outline" className="h-5 rounded border-border px-1.5 text-[10px] text-muted-foreground">
          {formatDateTimeUtc(entry.closedAt)}
        </Badge>
      </div>

      <p className="text-[12px] leading-relaxed text-muted-foreground">{entry.notes}</p>

      {entry.mistakes.length > 0 ? (
        <div>
          <p className="mb-1 text-[10px] uppercase tracking-[0.08em] text-muted-foreground">Mistakes</p>
          <ul className="space-y-1">
            {entry.mistakes.map((mistake) => (
              <li key={mistake} className="flex items-start gap-1.5 text-[11px] text-bear/90">
                <TriangleAlert className="mt-0.5 size-3 shrink-0" aria-hidden />
                {mistake}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="flex flex-wrap gap-1.5">
        {entry.tags.map((tag) => (
          <span key={tag} className="rounded border border-border bg-surface px-1.5 py-0.5 text-[10px] text-muted-foreground">
            {tag}
          </span>
        ))}
      </div>

      <div>
        <p className="mb-1 flex items-center gap-1 text-[10px] uppercase tracking-[0.08em] text-muted-foreground">
          <ImageIcon className="size-3" aria-hidden /> Screenshots
        </p>
        {entry.screenshots.length > 0 ? (
          <ul className="space-y-1">
            {entry.screenshots.map((shot) => (
              <li key={shot.name} className="rounded border border-border bg-surface/60 px-2 py-1.5">
                <p className="font-mono text-[10px] text-foreground">{shot.name}</p>
                <p className="text-[10px] text-muted-foreground">{shot.caption}</p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <BookOpen className="size-3" aria-hidden /> No screenshots attached.
          </p>
        )}
      </div>
    </div>
  );
}

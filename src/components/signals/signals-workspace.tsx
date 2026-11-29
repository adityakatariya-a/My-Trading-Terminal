"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, Clock, ShieldAlert, Zap } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { DataTable, type Column } from "@/components/data/data-table";
import { FilterSelect, SearchInput, SegmentedControl } from "@/components/data/table-controls";
import {
  DirectionBadge,
  ProvenanceBadge,
  ScorePill,
  StatusBadge,
} from "@/components/data/provenance-badge";
import { InlineEmpty } from "@/components/data/empty-state";
import { MiniStat } from "@/components/data/metric-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { signals, type Signal } from "@/lib/demo/account";
import { DEMO_AS_OF } from "@/lib/demo/provenance";
import { formatDateTimeUtc, formatPrice } from "@/lib/format";
import { cn } from "@/lib/utils";

const HISTORY_STATUSES = ["executed", "expired", "invalidated"];

const STRATEGY_OPTIONS = [
  { value: "all", label: "All strategies" },
  { value: "ema_pullback", label: "EMA pullback" },
  { value: "vwap_mean_reversion", label: "VWAP mean reversion" },
  { value: "range_breakout_retest", label: "Range breakout retest" },
  { value: "liquidity_sweep_reversal", label: "Liquidity sweep reversal" },
];

function rrFor(signal: Signal, index: number): number {
  const risk = Math.abs(signal.entry - signal.stop);
  return risk === 0 ? 0 : Math.abs(signal.takeProfits[index] - signal.entry) / risk;
}

export function SignalsWorkspace() {
  const [tab, setTab] = React.useState<"active" | "history">("active");
  const [query, setQuery] = React.useState("");
  const [strategy, setStrategy] = React.useState("all");
  const [direction, setDirection] = React.useState("all");
  const [selected, setSelected] = React.useState<Signal | null>(null);

  const pool = React.useMemo(
    () =>
      tab === "active"
        ? signals.filter((signal) => signal.status === "active")
        : signals.filter((signal) => HISTORY_STATUSES.includes(signal.status)),
    [tab],
  );

  const filtered = React.useMemo(() => {
    const needle = query.trim().toLowerCase();
    return pool.filter((signal) => {
      if (needle && !`${signal.symbol} ${signal.strategyLabel}`.toLowerCase().includes(needle)) {
        return false;
      }
      if (strategy !== "all" && signal.strategy !== strategy) return false;
      if (direction !== "all" && signal.direction !== direction) return false;
      return true;
    });
  }, [pool, query, strategy, direction]);

  const columns: Column<Signal>[] = [
    {
      key: "symbol",
      header: "Asset",
      sortable: true,
      sortValue: (row) => row.symbol,
      render: (row) => (
        <div className="flex min-w-0 flex-col">
          <span className="font-mono text-[13px] font-medium">{row.symbol}</span>
          <span className="text-[10px] text-muted-foreground">{row.exchange}</span>
        </div>
      ),
    },
    {
      key: "direction",
      header: "Side",
      sortable: true,
      sortValue: (row) => row.direction,
      render: (row) => <DirectionBadge direction={row.direction} />,
    },
    {
      key: "strategy",
      header: "Strategy",
      sortable: true,
      sortValue: (row) => row.strategyLabel,
      hideBelow: "lg",
      render: (row) => (
        <span className="text-[11px] text-muted-foreground">{row.strategyLabel}</span>
      ),
    },
    {
      key: "timeframe",
      header: "TF",
      align: "center",
      sortable: true,
      sortValue: (row) => row.timeframe,
      render: (row) => <span className="font-mono text-[11px]">{row.timeframe}</span>,
    },
    {
      key: "entry",
      header: "Entry",
      align: "right",
      sortable: true,
      sortValue: (row) => row.entry,
      render: (row) => <span className="font-mono text-[12px]">{formatPrice(row.entry)}</span>,
    },
    {
      key: "stop",
      header: "Stop",
      align: "right",
      sortable: true,
      sortValue: (row) => row.stop,
      render: (row) => (
        <span className="font-mono text-[12px] text-bear/85">{formatPrice(row.stop)}</span>
      ),
    },
    {
      key: "tp1",
      header: "TP1",
      align: "right",
      sortable: true,
      sortValue: (row) => rrFor(row, 0),
      hideBelow: "md",
      render: (row) => (
        <div className="flex flex-col items-end">
          <span className="font-mono text-[12px] text-bull/85">{formatPrice(row.takeProfits[0])}</span>
          <span className="font-mono text-[10px] text-muted-foreground">{rrFor(row, 0).toFixed(2)}R</span>
        </div>
      ),
    },
    {
      key: "tp2",
      header: "TP2",
      align: "right",
      sortable: true,
      sortValue: (row) => rrFor(row, 1),
      hideBelow: "lg",
      render: (row) => (
        <div className="flex flex-col items-end">
          <span className="font-mono text-[12px] text-bull/85">{formatPrice(row.takeProfits[1])}</span>
          <span className="font-mono text-[10px] text-muted-foreground">{rrFor(row, 1).toFixed(2)}R</span>
        </div>
      ),
    },
    {
      key: "tp3",
      header: "TP3",
      align: "right",
      sortable: true,
      sortValue: (row) => rrFor(row, 2),
      hideBelow: "xl",
      render: (row) => (
        <div className="flex flex-col items-end">
          <span className="font-mono text-[12px] text-bull/85">{formatPrice(row.takeProfits[2])}</span>
          <span className="font-mono text-[10px] text-muted-foreground">{rrFor(row, 2).toFixed(2)}R</span>
        </div>
      ),
    },
    {
      key: "size",
      header: "Size",
      align: "right",
      sortable: true,
      sortValue: (row) => row.size,
      hideBelow: "md",
      render: (row) => <span className="font-mono text-[12px]">{row.size}</span>,
    },
    {
      key: "score",
      header: "Score",
      align: "center",
      sortable: true,
      sortValue: (row) => row.score,
      render: (row) => <ScorePill score={row.score} />,
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      sortValue: (row) => row.status,
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "expiry",
      header: "Expires",
      align: "right",
      sortable: true,
      sortValue: (row) => row.expiresAt,
      hideBelow: "lg",
      render: (row) => (
        <span className="font-mono text-[10px] text-muted-foreground">
          {formatDateTimeUtc(row.expiresAt)}
        </span>
      ),
    },
  ];

  const activeCount = signals.filter((signal) => signal.status === "active").length;
  const executedCount = signals.filter((signal) => signal.status === "executed").length;

  return (
    <div className="space-y-4">
      <PageHeader
        title="Trade signals"
        meta={
          <>
            <ProvenanceBadge kind="demo" label="SAMPLE SIGNALS" />
            <Badge variant="outline" className="h-5 rounded border-border px-1.5 font-mono text-[10px] text-muted-foreground">
              AS OF {formatDateTimeUtc(DEMO_AS_OF)}
            </Badge>
          </>
        }
        description="Every setup the scanner produces, with entry, structural stop, three take-profit levels and a net-edge check against costs. Select a signal to inspect the full plan."
        actions={
          <Button asChild size="sm" variant="outline" className="h-8 text-xs">
            <Link href="/scanner">
              <Zap className="size-3.5" /> Run scan
            </Link>
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <MiniStat label="Active" value={String(activeCount)} tone="bull" />
        <MiniStat label="Executed today" value={String(executedCount)} tone="info" />
        <MiniStat label="Expired / invalidated" value={String(signals.filter((s) => s.status === "expired" || s.status === "invalidated").length)} />
        <MiniStat label="Avg net edge" value={`${Math.round(signals.reduce((sum, s) => sum + s.netEdgeBps, 0) / signals.length)} bps`} tone="info" />
      </div>

      <section className="rounded-lg border border-border bg-card">
        <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
          <SegmentedControl
            value={tab}
            onChange={(value) => setTab(value as "active" | "history")}
            ariaLabel="Signal status"
            options={[
              { value: "active", label: `Active (${activeCount})` },
              { value: "history", label: "History" },
            ]}
          />
          <SearchInput
            value={query}
            onChange={setQuery}
            placeholder="Search asset or strategy…"
            className="w-full sm:ml-2 sm:w-56"
          />
          <FilterSelect value={strategy} onChange={setStrategy} options={STRATEGY_OPTIONS} label="Strategy" />
          <SegmentedControl
            value={direction}
            onChange={setDirection}
            ariaLabel="Direction filter"
            options={[
              { value: "all", label: "All" },
              { value: "long", label: "Long" },
              { value: "short", label: "Short" },
            ]}
          />
          <span className="ml-auto font-mono text-[11px] text-muted-foreground">
            {filtered.length} of {pool.length}
          </span>
        </div>

        <DataTable
          columns={columns}
          rows={filtered}
          getRowKey={(row) => row.id}
          initialSort={{ key: "score", direction: "desc" }}
          onRowClick={(row) => setSelected(row)}
          dense
          empty={
            <InlineEmpty
              title={tab === "active" ? "No active signals" : "No signal history"}
              description={
                tab === "active"
                  ? "The last scan produced no qualified setups. That is a valid outcome, not an error."
                  : "No executed, expired or invalidated signals in this sample window."
              }
            />
          }
        />

        <div className="border-t border-border px-4 py-2 text-[10px] text-muted-foreground">
          Sample signals for interface development. Live signals require the analysis engine and
          are never generated without a stop loss.
        </div>
      </section>

      <SignalDetail signal={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

function SignalDetail({ signal, onClose }: { signal: Signal | null; onClose: () => void }) {
  return (
    <Dialog open={Boolean(signal)} onOpenChange={(open) => (!open ? onClose() : undefined)}>
      <DialogContent className="max-w-lg border-border bg-card">
        {signal ? (
          <>
            <DialogHeader>
              <div className="flex items-center gap-2">
                <DialogTitle className="font-mono text-base">{signal.symbol}</DialogTitle>
                <DirectionBadge direction={signal.direction} />
                <StatusBadge status={signal.status} />
                <ScorePill score={signal.score} />
              </div>
              <DialogDescription>
                {signal.strategyLabel} · {signal.timeframe} · {signal.exchange}
              </DialogDescription>
            </DialogHeader>

            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <MiniStat label="Entry" value={formatPrice(signal.entry)} />
                <MiniStat label="Stop" value={formatPrice(signal.stop)} tone="bear" />
                <MiniStat label="Size" value={String(signal.size)} />
                <MiniStat label="Net edge" value={`${signal.netEdgeBps} bps`} tone="info" />
              </div>

              <div className="rounded-md border border-border">
                <div className="grid grid-cols-4 gap-2 border-b border-border px-3 py-2 text-[10px] uppercase tracking-[0.08em] text-muted-foreground">
                  <span>Target</span>
                  <span className="text-right">Price</span>
                  <span className="text-right">R:R</span>
                  <span className="text-right">Costs</span>
                </div>
                {signal.takeProfits.map((price, index) => (
                  <div
                    key={index}
                    className="grid grid-cols-4 gap-2 border-b border-border/60 px-3 py-1.5 text-[12px] last:border-0"
                  >
                    <span className="font-mono text-muted-foreground">TP{index + 1}</span>
                    <span className="text-right font-mono text-bull/85">{formatPrice(price)}</span>
                    <span className="text-right font-mono">{rrFor(signal, index).toFixed(2)}R</span>
                    <span className="text-right font-mono text-muted-foreground">{signal.costBps} bps</span>
                  </div>
                ))}
              </div>

              <div className="flex items-start gap-2 rounded-md border border-bear/25 bg-bear/8 px-3 py-2 text-[11px] text-bear">
                <ShieldAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                <span>Invalidation: {signal.invalidation}</span>
              </div>

              <div className="flex items-center justify-between gap-2 text-[11px] text-muted-foreground">
                <span className="inline-flex items-center gap-1.5">
                  <Clock className="size-3" aria-hidden />
                  Created {formatDateTimeUtc(signal.createdAt)}
                </span>
                <span className="font-mono">Expires {formatDateTimeUtc(signal.expiresAt)}</span>
              </div>

              <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
                <Button asChild size="sm" className="h-8 text-xs">
                  <Link href={`/analysis/${signal.symbol}`}>
                    Open analysis <ArrowUpRight className="size-3.5" />
                  </Link>
                </Button>
                <Button size="sm" variant="outline" className="h-8 text-xs" disabled>
                  Copy to paper
                </Button>
                <span className={cn("ml-auto text-[10px]", "text-muted-foreground")}>
                  Execution arrives with the paper engine.
                </span>
              </div>
            </div>
          </>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}

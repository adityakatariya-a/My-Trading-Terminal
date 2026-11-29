"use client";

import * as React from "react";
import Link from "next/link";
import { ArrowUpRight, ClipboardList, Wallet } from "lucide-react";
import { toast } from "sonner";

import { PageHeader, SectionTitle } from "@/components/layout/page-header";
import { DataTable, type Column } from "@/components/data/data-table";
import { SegmentedControl } from "@/components/data/table-controls";
import {
  DirectionBadge,
  ProvenanceBadge,
  StatusBadge,
} from "@/components/data/provenance-badge";
import { InlineEmpty } from "@/components/data/empty-state";
import { MiniStat } from "@/components/data/metric-card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  closedTrades as demoClosed,
  metrics,
  openPositions as demoOpen,
  positionNotionalInr,
  unrealisedUsd,
  type ClosedTrade,
  type OpenPosition,
} from "@/lib/demo/account";
import { DEMO_AS_OF, FX_USD_INR, toInrMinor } from "@/lib/demo/provenance";
import {
  formatDateTimeUtc,
  formatMoney,
  formatPercent,
  formatPrice,
  formatR,
  formatSignedMoney,
} from "@/lib/format";
import { cn } from "@/lib/utils";

type Tab = "open" | "closed";

export function PaperWorkspace() {
  const [tab, setTab] = React.useState<Tab>("open");
  const [open, setOpen] = React.useState<OpenPosition[]>(demoOpen);
  const [closed, setClosed] = React.useState<ClosedTrade[]>(demoClosed);

  const unrealised = open.reduce((sum, position) => sum + toInrMinor(unrealisedUsd(position)), 0);

  function closePosition(position: OpenPosition) {
    const pnlUsd = unrealisedUsd(position);
    const pnlMinor = toInrMinor(pnlUsd);
    const risk = Math.abs(position.entry - position.stop);
    const r = risk === 0 ? 0 : (position.direction === "long" ? position.mark - position.entry : position.entry - position.mark) / risk;
    const trade: ClosedTrade = {
      id: `tr_${position.id}`,
      symbol: position.symbol,
      direction: position.direction,
      strategy: position.strategy,
      timeframe: position.timeframe,
      entry: position.entry,
      exit: position.mark,
      size: position.size,
      riskMinor: Math.round(risk * position.size * FX_USD_INR * 100),
      feesMinor: 0,
      netMinor: pnlMinor,
      r,
      openedAt: position.openedAt,
      closedAt: DEMO_AS_OF,
      exitReason: "manual",
      score: position.score,
      signalId: null,
    };
    setOpen((current) => current.filter((item) => item.id !== position.id));
    setClosed((current) => [trade, ...current]);
    toast.success(`${position.symbol} closed at ${formatPrice(position.mark)}`, {
      description: `Realised ${formatSignedMoney(pnlMinor)} · ${formatR(r)} (sample paper fill)`,
    });
  }

  const openColumns: Column<OpenPosition>[] = [
    {
      key: "symbol",
      header: "Asset",
      sortable: true,
      sortValue: (row) => row.symbol,
      render: (row) => (
        <div className="flex min-w-0 flex-col">
          <span className="font-mono text-[13px] font-medium">{row.symbol}</span>
          <span className="text-[10px] text-muted-foreground">{row.strategy.replace(/_/g, " ")} · {row.timeframe}</span>
        </div>
      ),
    },
    { key: "direction", header: "Side", sortable: true, sortValue: (row) => row.direction, render: (row) => <DirectionBadge direction={row.direction} /> },
    { key: "size", header: "Size", align: "right", sortable: true, sortValue: (row) => row.size, render: (row) => <span className="font-mono text-[12px]">{row.size}</span> },
    { key: "entry", header: "Entry", align: "right", sortable: true, sortValue: (row) => row.entry, hideBelow: "md", render: (row) => <span className="font-mono text-[12px] text-muted-foreground">{formatPrice(row.entry)}</span> },
    { key: "mark", header: "Mark", align: "right", sortable: true, sortValue: (row) => row.mark, render: (row) => <span className="font-mono text-[12px]">{formatPrice(row.mark)}</span> },
    { key: "stop", header: "Stop", align: "right", sortable: true, sortValue: (row) => row.stop, hideBelow: "lg", render: (row) => <span className="font-mono text-[12px] text-bear/85">{formatPrice(row.stop)}</span> },
    {
      key: "notional",
      header: "Notional",
      align: "right",
      sortable: true,
      sortValue: (row) => positionNotionalInr(row),
      hideBelow: "xl",
      render: (row) => <span className="font-mono text-[12px]">{formatMoney(positionNotionalInr(row))}</span>,
    },
    {
      key: "r",
      header: "R",
      align: "right",
      sortable: true,
      sortValue: (row) => {
        const risk = Math.abs(row.entry - row.stop);
        return risk === 0 ? 0 : (row.direction === "long" ? row.mark - row.entry : row.entry - row.mark) / risk;
      },
      render: (row) => {
        const risk = Math.abs(row.entry - row.stop);
        const r = risk === 0 ? 0 : (row.direction === "long" ? row.mark - row.entry : row.entry - row.mark) / risk;
        return <span className={cn("font-mono text-[12px]", r >= 0 ? "text-bull" : "text-bear")}>{formatR(r)}</span>;
      },
    },
    {
      key: "pnl",
      header: "Unrealised",
      align: "right",
      sortable: true,
      sortValue: (row) => unrealisedUsd(row),
      render: (row) => {
        const pnl = toInrMinor(unrealisedUsd(row));
        return <span className={cn("font-mono text-[12px] font-medium", pnl >= 0 ? "text-bull" : "text-bear")}>{formatSignedMoney(pnl)}</span>;
      },
    },
    {
      key: "opened",
      header: "Opened",
      align: "right",
      sortable: true,
      sortValue: (row) => row.openedAt,
      hideBelow: "lg",
      render: (row) => <span className="font-mono text-[10px] text-muted-foreground">{formatDateTimeUtc(row.openedAt)}</span>,
    },
    {
      key: "actions",
      header: "",
      align: "right",
      render: (row) => (
        <Button size="sm" variant="outline" className="h-7 text-[11px]" onClick={() => closePosition(row)}>
          Close
        </Button>
      ),
    },
  ];

  const closedColumns: Column<ClosedTrade>[] = [
    {
      key: "symbol",
      header: "Asset",
      sortable: true,
      sortValue: (row) => row.symbol,
      render: (row) => (
        <div className="flex min-w-0 flex-col">
          <span className="font-mono text-[13px] font-medium">{row.symbol}</span>
          <span className="text-[10px] text-muted-foreground">{row.strategy.replace(/_/g, " ")}</span>
        </div>
      ),
    },
    { key: "direction", header: "Side", sortable: true, sortValue: (row) => row.direction, render: (row) => <DirectionBadge direction={row.direction} /> },
    { key: "entry", header: "Entry", align: "right", sortable: true, sortValue: (row) => row.entry, hideBelow: "md", render: (row) => <span className="font-mono text-[12px] text-muted-foreground">{formatPrice(row.entry)}</span> },
    { key: "exit", header: "Exit", align: "right", sortable: true, sortValue: (row) => row.exit, render: (row) => <span className="font-mono text-[12px]">{formatPrice(row.exit)}</span> },
    {
      key: "reason",
      header: "Exit reason",
      sortable: true,
      sortValue: (row) => row.exitReason,
      hideBelow: "lg",
      render: (row) => <StatusBadge status={row.exitReason} />,
    },
    {
      key: "r",
      header: "R",
      align: "right",
      sortable: true,
      sortValue: (row) => row.r,
      render: (row) => <span className={cn("font-mono text-[12px]", row.r >= 0 ? "text-bull" : "text-bear")}>{formatR(row.r)}</span>,
    },
    {
      key: "fees",
      header: "Fees",
      align: "right",
      sortable: true,
      sortValue: (row) => row.feesMinor,
      hideBelow: "xl",
      render: (row) => <span className="font-mono text-[12px] text-muted-foreground">{formatMoney(row.feesMinor)}</span>,
    },
    {
      key: "net",
      header: "Net P&L",
      align: "right",
      sortable: true,
      sortValue: (row) => row.netMinor,
      render: (row) => <span className={cn("font-mono text-[12px] font-medium", row.netMinor >= 0 ? "text-bull" : "text-bear")}>{formatSignedMoney(row.netMinor)}</span>,
    },
    {
      key: "closed",
      header: "Closed",
      align: "right",
      sortable: true,
      sortValue: (row) => row.closedAt,
      hideBelow: "lg",
      render: (row) => <span className="font-mono text-[10px] text-muted-foreground">{formatDateTimeUtc(row.closedAt)}</span>,
    },
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Paper trading"
        meta={
          <>
            <ProvenanceBadge kind="demo" label="SAMPLE FILLS" />
            <Badge variant="outline" className="h-5 rounded border-bull/25 bg-bull/8 px-1.5 font-mono text-[10px] text-bull">
              PAPER ONLY
            </Badge>
          </>
        }
        description="Simulated positions and executions. No real orders are placed. Closing a position here books a sample fill at the last mark and moves it to the closed book."
        actions={
          <Button asChild size="sm" variant="outline" className="h-8 text-xs">
            <Link href="/signals">
              <ClipboardList className="size-3.5" /> View signals
            </Link>
          </Button>
        }
      />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <MiniStat label="Equity" value={formatMoney(metrics.equityMinor)} />
        <MiniStat label="Unrealised" value={formatSignedMoney(unrealised)} tone={unrealised >= 0 ? "bull" : "bear"} />
        <MiniStat label="Realised (month)" value={formatSignedMoney(metrics.monthPnlMinor)} tone={metrics.monthPnlMinor >= 0 ? "bull" : "bear"} />
        <MiniStat label="Open positions" value={`${open.length}/${metrics.maxPositions}`} />
        <MiniStat label="Exposure" value={formatMoney(metrics.exposureMinor)} tone="info" />
        <MiniStat label="Win rate" value={formatPercent(metrics.winRate, { decimals: 1 })} />
      </div>

      <section className="rounded-lg border border-border bg-card">
        <div className="flex flex-wrap items-center gap-2 border-b border-border px-4 py-3">
          <SegmentedControl
            value={tab}
            onChange={(value) => setTab(value as Tab)}
            ariaLabel="Paper book"
            options={[
              { value: "open", label: `Open (${open.length})` },
              { value: "closed", label: `Closed (${closed.length})` },
            ]}
          />
          <span className="ml-auto inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
            <Wallet className="size-3.5" aria-hidden />
            Marked to last verified price · {formatDateTimeUtc(DEMO_AS_OF)}
          </span>
        </div>

        {tab === "open" ? (
          <DataTable
            columns={openColumns}
            rows={open}
            getRowKey={(row) => row.id}
            initialSort={{ key: "pnl", direction: "desc" }}
            dense
            empty={<InlineEmpty title="No open positions" description="Flat is a position. New paper fills will appear here." />}
          />
        ) : (
          <DataTable
            columns={closedColumns}
            rows={closed}
            getRowKey={(row) => row.id}
            initialSort={{ key: "closed", direction: "desc" }}
            dense
            empty={<InlineEmpty title="No closed trades" description="Closed paper trades and their realised P&L appear here." />}
          />
        )}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2 text-[10px] text-muted-foreground">
          <span>Sample paper account. Fills are simulated and do not represent real execution.</span>
          <span className="font-mono">fees incl. in realised P&L</span>
        </div>
      </section>

      <section className="rounded-lg border border-border bg-card">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <SectionTitle title="Execution history" description="Every paper fill in this session, newest first." />
          <Button asChild variant="ghost" size="sm" className="h-7 text-[11px]">
            <Link href="/journal">
              Journal <ArrowUpRight className="size-3" />
            </Link>
          </Button>
        </div>
        <ul className="divide-y divide-border/70">
          {closed.slice(0, 6).map((trade) => (
            <li key={`exec-${trade.id}`} className="flex items-center justify-between gap-3 px-4 py-2 text-[11px]">
              <span className="flex items-center gap-2">
                <span className="font-mono text-foreground">{trade.symbol}</span>
                <DirectionBadge direction={trade.direction} />
                <span className="text-muted-foreground">{trade.exitReason.replace(/_/g, " ")}</span>
              </span>
              <span className="flex items-center gap-3 font-mono">
                <span className="text-muted-foreground">{formatDateTimeUtc(trade.closedAt)}</span>
                <span className={trade.netMinor >= 0 ? "text-bull" : "text-bear"}>{formatSignedMoney(trade.netMinor)}</span>
              </span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

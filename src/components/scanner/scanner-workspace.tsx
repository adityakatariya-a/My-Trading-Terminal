"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { Loader2, Play, RotateCcw, SlidersHorizontal, X } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { DataTable, type Column } from "@/components/data/data-table";
import { FilterSelect, SearchInput, SegmentedControl } from "@/components/data/table-controls";
import { DirectionBadge, ProvenanceBadge, ScorePill, StatusBadge } from "@/components/data/provenance-badge";
import { InlineEmpty } from "@/components/data/empty-state";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  marketOptions,
  scanRows,
  scanStats,
  strategyOptions,
  timeframeOptions,
  type ScanRow,
} from "@/lib/demo/scanner";
import { formatDateTimeUtc, formatPercent, formatPrice } from "@/lib/format";
import { cn } from "@/lib/utils";

const STATUS_OPTIONS = [
  { value: "all", label: "All statuses" },
  { value: "actionable", label: "Actionable" },
  { value: "executed", label: "Executed" },
  { value: "expired", label: "Expired" },
  { value: "invalidated", label: "Invalidated" },
  { value: "no_trade", label: "No trade" },
];

export function ScannerWorkspace() {
  const router = useRouter();
  const [query, setQuery] = React.useState("");
  const [strategy, setStrategy] = React.useState("all");
  const [timeframe, setTimeframe] = React.useState("all");
  const [market, setMarket] = React.useState("all");
  const [status, setStatus] = React.useState("all");
  const [direction, setDirection] = React.useState("all");
  const [scanning, setScanning] = React.useState(false);
  const [lastScan, setLastScan] = React.useState(scanStats.asOf);
  const [scanCount, setScanCount] = React.useState(0);

  const filtered = React.useMemo(() => {
    const needle = query.trim().toLowerCase();
    return scanRows.filter((row) => {
      if (needle && !`${row.symbol} ${row.name} ${row.exchange}`.toLowerCase().includes(needle)) {
        return false;
      }
      if (strategy !== "all" && row.strategy !== strategy) return false;
      if (timeframe !== "all" && row.timeframe !== timeframe) return false;
      if (market !== "all" && row.market !== market) return false;
      if (direction !== "all" && row.direction !== direction) return false;
      if (status === "actionable" && !(row.status === "active" || row.status === "executed")) {
        return false;
      }
      if (status !== "all" && status !== "actionable" && row.status !== status) return false;
      return true;
    });
  }, [query, strategy, timeframe, market, status, direction]);

  const activeFilters =
    (query ? 1 : 0) +
    [strategy, timeframe, market, status, direction].filter((value) => value !== "all").length;

  function reset() {
    setQuery("");
    setStrategy("all");
    setTimeframe("all");
    setMarket("all");
    setStatus("all");
    setDirection("all");
  }

  function runScan() {
    setScanning(true);
    window.setTimeout(() => {
      setScanning(false);
      setLastScan(new Date().toISOString());
      setScanCount((count) => count + 1);
    }, 1_400);
  }

  const columns: Column<ScanRow>[] = [
    {
      key: "symbol",
      header: "Asset",
      sortable: true,
      sortValue: (row) => row.symbol,
      render: (row) => (
        <div className="flex min-w-0 flex-col">
          <span className="font-mono text-[13px] font-medium">{row.symbol}</span>
          <span className="text-[10px] text-muted-foreground">{row.name}</span>
        </div>
      ),
    },
    {
      key: "exchange",
      header: "Exchange",
      sortable: true,
      sortValue: (row) => row.exchange,
      hideBelow: "lg",
      render: (row) => (
        <span className="text-[11px] text-muted-foreground">{row.exchange}</span>
      ),
    },
    {
      key: "price",
      header: "Price",
      align: "right",
      sortable: true,
      sortValue: (row) => row.price,
      render: (row) => (
        <div className="flex flex-col items-end">
          <span className="font-mono text-[12px]">{formatPrice(row.price)}</span>
          <span
            className={cn(
              "font-mono text-[10px]",
              row.change24hPct >= 0 ? "text-bull" : "text-bear",
            )}
          >
            {formatPercent(row.change24hPct, { sign: true })}
          </span>
        </div>
      ),
    },
    {
      key: "direction",
      header: "Bias",
      sortable: true,
      sortValue: (row) => row.direction,
      render: (row) =>
        row.direction === "neutral" ? (
          <span className="text-[11px] text-muted-foreground">NEUTRAL</span>
        ) : (
          <DirectionBadge direction={row.direction} />
        ),
    },
    {
      key: "strategy",
      header: "Strategy",
      sortable: true,
      sortValue: (row) => row.strategyLabel,
      hideBelow: "md",
      render: (row) => (
        <span className="text-[11px] text-muted-foreground">{row.strategyLabel}</span>
      ),
    },
    {
      key: "timeframe",
      header: "TF",
      align: "center",
      sortable: true,
      sortValue: (row) => Number(row.timeframe.replace(/\D/g, "")) * (row.timeframe.includes("h") ? 60 : 1),
      render: (row) => <span className="font-mono text-[11px]">{row.timeframe}</span>,
    },
    {
      key: "entry",
      header: "Entry",
      align: "right",
      sortable: true,
      sortValue: (row) => row.entry ?? Number.POSITIVE_INFINITY,
      render: (row) => (
        <span className="font-mono text-[12px]">
          {row.entry === null ? "—" : formatPrice(row.entry)}
        </span>
      ),
    },
    {
      key: "stop",
      header: "Stop",
      align: "right",
      sortable: true,
      sortValue: (row) => row.stop ?? Number.POSITIVE_INFINITY,
      hideBelow: "md",
      render: (row) => (
        <span className="font-mono text-[12px] text-bear/85">
          {row.stop === null ? "—" : formatPrice(row.stop)}
        </span>
      ),
    },
    {
      key: "tp",
      header: "Take profit",
      align: "right",
      sortable: true,
      sortValue: (row) => row.takeProfit ?? Number.POSITIVE_INFINITY,
      hideBelow: "lg",
      render: (row) => (
        <span className="font-mono text-[12px] text-bull/85">
          {row.takeProfit === null ? "—" : formatPrice(row.takeProfit)}
        </span>
      ),
    },
    {
      key: "rr",
      header: "R:R",
      align: "right",
      sortable: true,
      sortValue: (row) => row.rr ?? 0,
      render: (row) => (
        <span className="font-mono text-[12px]">
          {row.rr === null ? "—" : `${row.rr.toFixed(2)}`}
        </span>
      ),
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
  ];

  return (
    <div className="space-y-4">
      <PageHeader
        title="Automatic scanner"
        meta={
          <>
            <ProvenanceBadge kind="demo" label="SAMPLE SCAN" />
            <Badge variant="outline" className="h-5 rounded border-border px-1.5 font-mono text-[10px] text-muted-foreground">
              LAST {formatDateTimeUtc(lastScan)}
            </Badge>
          </>
        }
        description="Ranked setups across the configured universe and timeframes. Setups that fail a gate appear with an explicit reason instead of being hidden."
        actions={
          <>
            <Button
              variant="outline"
              size="sm"
              className="h-8 text-xs"
              onClick={reset}
              disabled={activeFilters === 0}
            >
              <RotateCcw className="size-3.5" /> Reset
            </Button>
            <Button size="sm" className="h-8 text-xs" onClick={runScan} disabled={scanning}>
              {scanning ? (
                <>
                  <Loader2 className="size-3.5 animate-spin" /> Scanning…
                </>
              ) : (
                <>
                  <Play className="size-3.5" /> Run scan
                </>
              )}
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
        <SummaryTile label="Evaluated" value={String(scanStats.evaluated)} />
        <SummaryTile label="Setups" value={String(scanStats.setups)} tone="bull" />
        <SummaryTile label="No trade" value={String(scanStats.noTrade)} tone="muted" />
        <SummaryTile label="Watching" value={String(scanStats.watching)} tone="warn" />
        <SummaryTile label="Duration" value={`${(scanStats.durationMs / 1000).toFixed(1)}s`} />
      </div>

      <section className="rounded-lg border border-border bg-card">
        <div className="border-b border-border px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
              <SlidersHorizontal className="size-3.5" aria-hidden />
              Filters
            </div>
            <SearchInput
              value={query}
              onChange={setQuery}
              placeholder="Search asset or exchange…"
              className="w-full sm:w-56"
            />
            <FilterSelect value={market} onChange={setMarket} options={marketOptions} label="Market" />
            <FilterSelect value={strategy} onChange={setStrategy} options={strategyOptions} label="Strategy" />
            <FilterSelect value={timeframe} onChange={setTimeframe} options={timeframeOptions} label="Timeframe" />
            <FilterSelect value={status} onChange={setStatus} options={STATUS_OPTIONS} label="Status" />
            <div className="ml-auto flex items-center gap-2">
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
            </div>
          </div>
          {activeFilters > 0 ? (
            <div className="mt-2 flex items-center gap-2 text-[11px] text-muted-foreground">
              <span>
                {filtered.length} of {scanRows.length} rows
              </span>
              <button
                type="button"
                onClick={reset}
                className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11px] text-primary hover:bg-primary/10 focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none"
              >
                <X className="size-3" /> Clear filters
              </button>
            </div>
          ) : null}
        </div>

        <DataTable
          columns={columns}
          rows={filtered}
          getRowKey={(row) => row.id}
          initialSort={{ key: "score", direction: "desc" }}
          onRowClick={(row) => router.push(`/analysis/${row.symbol}`)}
          dense
          empty={
            <InlineEmpty
              title="No rows match these filters"
              description="Loosen a filter or clear the search to see the full scan."
            />
          }
        />

        {scanning ? (
          <div className="border-t border-border px-4 py-2">
            <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
              <Loader2 className="size-3 animate-spin" aria-hidden />
              Scanning 8 symbols × 3 timeframes…
            </div>
            <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-white/8">
              <div className="h-full w-1/2 animate-pulse rounded-full bg-primary" />
            </div>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-4 py-2 text-[10px] text-muted-foreground">
          <span>
            Sample scan result for interface development. The engine scan API arrives in a
            later phase; this table is not a live scan.
          </span>
          <span className="font-mono">
            {scanCount > 0 ? `${scanCount} manual run${scanCount > 1 ? "s" : ""} this session` : "engine scan pending"}
          </span>
        </div>
      </section>

      <section className="rounded-lg border border-border bg-card">
        <div className="border-b border-border px-4 py-3">
          <h2 className="text-[13px] font-semibold tracking-tight">No-trade &amp; watching</h2>
          <p className="mt-0.5 text-[11px] text-muted-foreground">
            Symbols that were evaluated and deliberately produced no setup. Reasons are shown,
            never suppressed.
          </p>
        </div>
        <ul className="divide-y divide-border/70">
          {scanRows
            .filter((row) => row.status === "no_trade" || row.status === "watching")
            .map((row) => (
              <li
                key={row.id}
                className="flex flex-col gap-1 px-4 py-2.5 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[12px]">{row.symbol}</span>
                  <span className="font-mono text-[10px] text-muted-foreground">{row.timeframe}</span>
                  <StatusBadge status={row.status} />
                </div>
                <p className="text-[11px] text-muted-foreground">{row.reason}</p>
              </li>
            ))}
        </ul>
      </section>
    </div>
  );
}

function SummaryTile({
  label,
  value,
  tone = "neutral",
}: {
  label: string;
  value: string;
  tone?: "neutral" | "bull" | "warn" | "muted";
}) {
  return (
    <div className="rounded-md border border-border bg-card px-3 py-2">
      <p className="text-[10px] uppercase tracking-[0.08em] text-muted-foreground">{label}</p>
      <p
        className={cn(
          "mt-0.5 font-mono text-base font-semibold tnum",
          tone === "bull" ? "text-bull" : tone === "warn" ? "text-warn" : tone === "muted" ? "text-muted-foreground" : "",
        )}
      >
        {value}
      </p>
    </div>
  );
}

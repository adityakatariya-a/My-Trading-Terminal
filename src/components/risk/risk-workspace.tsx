"use client";

import * as React from "react";
import { Calculator, Info, ShieldCheck, TriangleAlert } from "lucide-react";

import { PageHeader, SectionTitle } from "@/components/layout/page-header";
import { MiniStat } from "@/components/data/metric-card";
import { ProvenanceBadge } from "@/components/data/provenance-badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Badge } from "@/components/ui/badge";
import { metrics, openPositions } from "@/lib/demo/account";
import { riskConfig } from "@/lib/demo/config";
import { DEMO_AS_OF, FX_USD_INR } from "@/lib/demo/provenance";
import { formatDateTimeUtc, formatMoney, formatPercent, formatPrice } from "@/lib/format";
import { cn } from "@/lib/utils";

const TAKER_FEE_BPS = 60;
const SLIPPAGE_BPS = 2;

function toNumber(value: string): number {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

export function RiskWorkspace() {
  const [capital, setCapital] = React.useState(String(metrics.capitalMinor / 100));
  const [riskPct, setRiskPct] = React.useState("0.5");
  const [direction, setDirection] = React.useState<"long" | "short">("long");
  const [entry, setEntry] = React.useState("58812.40");
  const [stop, setStop] = React.useState("58420.00");
  const [leverage, setLeverage] = React.useState("1");

  const capitalValue = toNumber(capital);
  const riskAmount = (capitalValue * toNumber(riskPct)) / 100;
  const entryValue = toNumber(entry);
  const stopValue = toNumber(stop);
  const stopDistance = Math.abs(entryValue - stopValue);
  const stopValid = stopDistance > 0 && entryValue > 0;
  const riskPerUnitUsd = stopDistance;

  const sizeUnits = stopValid && riskPerUnitUsd > 0 ? riskAmount / riskPerUnitUsd : 0;
  const notionalUsd = sizeUnits * entryValue;
  const notionalInr = notionalUsd * FX_USD_INR;
  const leverageUsed = capitalValue > 0 ? notionalInr / capitalValue : 0;
  const feeUsd = (notionalUsd * (TAKER_FEE_BPS + SLIPPAGE_BPS)) / 10_000;
  const feeInr = feeUsd * FX_USD_INR;
  const totalRisk = riskAmount + feeInr;
  const directionValid =
    direction === "long" ? stopValue < entryValue : stopValue > entryValue;

  const dailyPct = Math.min(100, (Math.max(0, -metrics.todayPnlMinor) / metrics.dailyLossLimitMinor) * 100);
  const weeklyPct = Math.min(100, (Math.max(0, -metrics.weekPnlMinor) / metrics.weeklyLossLimitMinor) * 100);
  const exposurePct = Math.min(100, metrics.exposurePct);
  const drawdownPct = Math.min(100, (Math.abs(metrics.maxDrawdownMinor) / metrics.capitalMinor) * 100);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Risk management"
        meta={
          <>
            <ProvenanceBadge kind="demo" label="SAMPLE RISK" />
            <Badge variant="outline" className="h-5 rounded border-border px-1.5 font-mono text-[10px] text-muted-foreground">
              CONFIG v{riskConfig.version} · {formatDateTimeUtc(DEMO_AS_OF)}
            </Badge>
          </>
        }
        description="Position sizing and hard limits. Sizing is deterministic: the LLM never sets risk. Fees and slippage are included in the risk figure so a scalp is never sized as if execution were free."
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MiniStat label="Risk per trade" value={formatPercent(riskConfig.riskPerTradeBps / 100, { decimals: 1 })} tone="bull" />
        <MiniStat label="Open risk at stops" value={formatMoney(metrics.openRiskMinor)} tone={metrics.openRiskPct > 2 ? "warn" : "info"} />
        <MiniStat label="Max drawdown" value={formatMoney(metrics.maxDrawdownMinor)} tone="bear" />
        <MiniStat label="Min R:R / min edge" value={`${riskConfig.minRr.toFixed(1)}R · ${riskConfig.minNetEdgeBps} bps`} />
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <section className="rounded-lg border border-border bg-card xl:col-span-2">
          <div className="border-b border-border px-4 py-3">
            <SectionTitle
              title="Position size calculator"
              description="Edit the inputs to size a trade under the current risk limit. Values update immediately."
              actions={<Calculator className="size-4 text-muted-foreground" aria-hidden />}
            />
          </div>
          <div className="grid gap-4 p-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="capital" className="text-[11px] text-muted-foreground">Account capital (₹)</Label>
              <Input id="capital" value={capital} onChange={(event) => setCapital(event.target.value)} className="h-8 bg-surface font-mono text-[13px]" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="risk" className="text-[11px] text-muted-foreground">Risk per trade (%)</Label>
              <Input id="risk" value={riskPct} onChange={(event) => setRiskPct(event.target.value)} className="h-8 bg-surface font-mono text-[13px]" />
            </div>
            <div className="space-y-1.5">
              <Label className="text-[11px] text-muted-foreground">Direction</Label>
              <Select value={direction} onValueChange={(value) => setDirection(value as "long" | "short")}>
                <SelectTrigger size="sm" className="h-8 w-full border-border bg-surface text-[13px]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="long" className="text-[13px]">Long</SelectItem>
                  <SelectItem value="short" className="text-[13px]">Short</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="leverage" className="text-[11px] text-muted-foreground">Leverage cap (×)</Label>
              <Input id="leverage" value={leverage} onChange={(event) => setLeverage(event.target.value)} className="h-8 bg-surface font-mono text-[13px]" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="entry" className="text-[11px] text-muted-foreground">Entry price (USD)</Label>
              <Input id="entry" value={entry} onChange={(event) => setEntry(event.target.value)} className="h-8 bg-surface font-mono text-[13px]" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="stop" className="text-[11px] text-muted-foreground">Stop price (USD)</Label>
              <Input id="stop" value={stop} onChange={(event) => setStop(event.target.value)} className="h-8 bg-surface font-mono text-[13px]" />
            </div>
          </div>

          <div className="border-t border-border p-4">
            {!stopValid || !directionValid ? (
              <div className="flex items-start gap-2 rounded-md border border-bear/25 bg-bear/8 px-3 py-2 text-[12px] text-bear">
                <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
                <span>
                  A {direction} requires a stop {direction === "long" ? "below" : "above"} the entry.
                  No size is produced until the stop is valid — a trade without a stop is never sized.
                </span>
              </div>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <MiniStat label="Risk amount" value={formatMoney(riskAmount * 100)} tone="info" />
                <MiniStat label="Position size" value={`${sizeUnits.toFixed(6)} units`} />
                <MiniStat label="Notional" value={`${formatPrice(notionalUsd)} · ${formatMoney(notionalInr * 100)}`} />
                <MiniStat
                  label="Fees + slippage"
                  value={formatMoney(feeInr * 100)}
                  tone="warn"
                />
                <MiniStat label="Total risk incl. costs" value={formatMoney(totalRisk * 100)} tone="bear" />
                <MiniStat label="Leverage used" value={`${leverageUsed.toFixed(2)}×`} tone={leverageUsed > toNumber(leverage) ? "bear" : "bull"} />
                <MiniStat label="Stop distance" value={`${stopDistance.toFixed(2)} USD`} />
                <MiniStat label="Max loss at stop" value={formatMoney((riskAmount + feeInr) * 100)} tone="bear" />
              </div>
            )}
            <p className="mt-3 flex items-start gap-1.5 text-[10px] leading-relaxed text-muted-foreground">
              <Info className="mt-0.5 size-3 shrink-0" aria-hidden />
              Assumes {TAKER_FEE_BPS} bps taker fee per side plus {SLIPPAGE_BPS} bps slippage on the
              round trip. On Coinbase this fee drag is large relative to a scalp, so most 1m setups
              will fail the net-edge gate and correctly return no trade.
            </p>
          </div>
        </section>

        <div className="space-y-4">
          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Limit usage" description="Against the configured hard limits." />
            </div>
            <div className="space-y-3 p-4">
              <Usage label="Daily loss" used={Math.max(0, -metrics.todayPnlMinor)} limit={metrics.dailyLossLimitMinor} pct={dailyPct} />
              <Usage label="Weekly loss" used={Math.max(0, -metrics.weekPnlMinor)} limit={metrics.weeklyLossLimitMinor} pct={weeklyPct} />
              <Usage label="Portfolio exposure" used={metrics.exposureMinor} limit={metrics.capitalMinor} pct={exposurePct} tone="info" />
              <Usage label="Max drawdown" used={Math.abs(metrics.maxDrawdownMinor)} limit={metrics.capitalMinor} pct={drawdownPct} tone="bear" />
              <div className="flex items-center justify-between rounded-md border border-border bg-surface/60 px-3 py-2 text-[11px]">
                <span className="text-muted-foreground">Open positions</span>
                <span className="font-mono">
                  {openPositions.length} / {metrics.maxPositions}
                </span>
              </div>
            </div>
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Open risk by position" description="Risk to stop per open paper trade." />
            </div>
            <ul className="divide-y divide-border/70">
              {openPositions.map((position) => {
                const riskUsd = Math.abs(position.entry - position.stop) * position.size;
                return (
                  <li key={position.id} className="flex items-center justify-between px-4 py-2 text-[12px]">
                    <span className="font-mono">{position.symbol}</span>
                    <span className="font-mono text-muted-foreground">
                      {formatMoney(riskUsd * FX_USD_INR * 100)}
                    </span>
                  </li>
                );
              })}
            </ul>
          </section>

          <section className="rounded-lg border border-border bg-card">
            <div className="border-b border-border px-4 py-3">
              <SectionTitle title="Quality gates" description="Applied before any trade is allowed." />
            </div>
            <ul className="space-y-2 p-4 text-[11px]">
              <Gate label="Minimum R:R" value={`${riskConfig.minRr.toFixed(1)}R`} ok />
              <Gate label="Minimum net edge" value={`${riskConfig.minNetEdgeBps} bps`} ok />
              <Gate label="Maximum spread" value={`${riskConfig.maxSpreadBps} bps`} ok />
              <Gate label="Minimum score" value={`${riskConfig.minScore}/100`} ok />
              <Gate label="Kill switch" value={riskConfig.killSwitch ? "ENGAGED" : "off"} ok={!riskConfig.killSwitch} />
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}

function Usage({
  label,
  used,
  limit,
  pct,
  tone = "bull",
}: {
  label: string;
  used: number;
  limit: number;
  pct: number;
  tone?: "bull" | "bear" | "info" | "warn";
}) {
  const color = tone === "bear" ? "bg-bear" : tone === "warn" ? "bg-warn" : tone === "info" ? "bg-info" : "bg-bull";
  const near = pct > 80;
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2 text-[11px]">
        <span className="text-muted-foreground">{label}</span>
        <span className={cn("font-mono", near ? "text-bear" : "text-foreground")}>{formatMoney(used)}</span>
      </div>
      <div className="mt-1.5 h-1 w-full overflow-hidden rounded-full bg-white/8">
        <div className={cn("h-full rounded-full", near ? "bg-bear" : color)} style={{ width: `${pct}%` }} />
      </div>
      <p className="mt-1 text-[10px] text-muted-foreground/70">
        limit {formatMoney(limit)} · {formatPercent(pct, { decimals: 1 })} used
      </p>
    </div>
  );
}

function Gate({ label, value, ok }: { label: string; value: string; ok: boolean }) {
  return (
    <li className="flex items-center justify-between">
      <span className="inline-flex items-center gap-1.5 text-muted-foreground">
        <ShieldCheck className={cn("size-3", ok ? "text-bull" : "text-bear")} aria-hidden />
        {label}
      </span>
      <span className={cn("font-mono", ok ? "text-foreground" : "text-bear")}>{value}</span>
    </li>
  );
}

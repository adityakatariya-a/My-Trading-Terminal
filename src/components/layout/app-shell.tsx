"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AlertTriangle, Menu, Radio } from "lucide-react";

import { navGroups, isActivePath } from "@/components/layout/nav-items";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Separator } from "@/components/ui/separator";
import type { EngineHealth } from "@/lib/engine/types";
import { cn } from "@/lib/utils";
import {
  dailyLossUsedMinor,
  entriesBlockedByPositions,
  metrics,
  openPositions,
  weeklyLossUsedMinor,
} from "@/lib/demo/account";
import { formatMoney, formatPercent } from "@/lib/format";

function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <Link
      href="/"
      className="flex items-center gap-2.5 rounded-md focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none"
    >
      <span className="grid size-8 shrink-0 place-items-center rounded-md border border-bull/25 bg-bull/10 font-mono text-xs font-bold text-bull">
        TI
      </span>
      {compact ? null : (
        <span className="flex flex-col leading-tight">
          <span className="text-[13px] font-semibold tracking-tight">Trading Intelligence</span>
          <span className="text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
            Scalping terminal
          </span>
        </span>
      )}
    </Link>
  );
}

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();
  return (
    <nav aria-label="Primary" className="flex flex-col gap-5">
      {navGroups.map((group) => (
        <div key={group.title}>
          <p className="mb-1.5 px-2 text-[10px] font-medium uppercase tracking-[0.14em] text-muted-foreground/70">
            {group.title}
          </p>
          <ul className="space-y-0.5">
            {group.items.map((item) => {
              const active = isActivePath(pathname, item.href);
              const Icon = item.icon;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    aria-current={active ? "page" : undefined}
                    title={item.description}
                    className={cn(
                      "group flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[13px] transition-colors focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none",
                      active
                        ? "bg-white/[0.06] font-medium text-foreground"
                        : "text-muted-foreground hover:bg-white/[0.03] hover:text-foreground",
                    )}
                  >
                    <Icon
                      className={cn(
                        "size-4 shrink-0",
                        active ? "text-primary" : "text-muted-foreground/70 group-hover:text-foreground",
                      )}
                      aria-hidden
                    />
                    <span className="truncate">{item.label}</span>
                    {active ? (
                      <span className="ml-auto h-1.5 w-1.5 rounded-full bg-primary" aria-hidden />
                    ) : null}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function EngineChip({ health }: { health: EngineHealth | null }) {
  const status = health?.status ?? "offline";
  const dot =
    status === "ok" ? "bg-bull" : status === "degraded" ? "bg-warn" : "bg-bear";
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-2 py-1 text-[11px] text-muted-foreground"
      title={
        health
          ? `Engine v${health.version} · ${health.providers
              .map((provider) => `${provider.provider}: ${provider.status}`)
              .join(" · ")}`
          : "Analysis engine unreachable"
      }
    >
      <span className={cn("size-1.5 rounded-full", dot)} aria-hidden />
      <span className="hidden sm:inline">Engine</span>
      <span className="capitalize">{status === "ok" ? "healthy" : status}</span>
    </span>
  );
}

function Clock() {
  const [now, setNow] = React.useState<string | null>(null);
  React.useEffect(() => {
    function tick() {
      const date = new Date();
      setNow(
        `${String(date.getUTCHours()).padStart(2, "0")}:${String(
          date.getUTCMinutes(),
        ).padStart(2, "0")}:${String(date.getUTCSeconds()).padStart(2, "0")} UTC`,
      );
    }
    tick();
    const timer = window.setInterval(tick, 1_000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <span className="hidden font-mono text-[11px] text-muted-foreground lg:inline">
      {now ?? "--:--:-- UTC"}
    </span>
  );
}

function RiskStrip() {
  const dailyPct = Math.min(100, (dailyLossUsedMinor / metrics.dailyLossLimitMinor) * 100);
  const weeklyPct = Math.min(100, (weeklyLossUsedMinor / metrics.weeklyLossLimitMinor) * 100);
  const exposurePct = Math.min(100, metrics.exposurePct);
  const blocked = entriesBlockedByPositions;

  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-b border-border bg-surface/60 px-4 py-1.5 text-[11px] lg:px-6">
      <span className="flex items-center gap-1.5 text-muted-foreground">
        <Radio className="size-3 text-bull" aria-hidden />
        Paper mode
      </span>
      <span className="hidden items-center gap-1.5 text-muted-foreground sm:flex">
        Daily loss
        <span className="font-mono text-foreground">{formatMoney(dailyLossUsedMinor)}</span>
        <span className="text-muted-foreground/60">/ {formatMoney(metrics.dailyLossLimitMinor)}</span>
        <Bar pct={dailyPct} tone={dailyPct > 80 ? "bear" : "bull"} />
      </span>
      <span className="hidden items-center gap-1.5 text-muted-foreground md:flex">
        Weekly loss
        <span className="font-mono text-foreground">{formatMoney(weeklyLossUsedMinor)}</span>
        <span className="text-muted-foreground/60">/ {formatMoney(metrics.weeklyLossLimitMinor)}</span>
        <Bar pct={weeklyPct} tone={weeklyPct > 80 ? "bear" : "bull"} />
      </span>
      <span className="hidden items-center gap-1.5 text-muted-foreground lg:flex">
        Exposure
        <span className="font-mono text-foreground">{formatPercent(metrics.exposurePct, { decimals: 1 })}</span>
        <Bar pct={exposurePct} tone={exposurePct > 85 ? "warn" : "info"} />
      </span>
      <span className="flex items-center gap-1.5 text-muted-foreground">
        Positions
        <span className="font-mono text-foreground">
          {openPositions.length}/{metrics.maxPositions}
        </span>
      </span>
      <span
        className={cn(
          "ml-auto inline-flex items-center gap-1.5 rounded px-1.5 py-0.5 font-medium",
          blocked ? "bg-warn/10 text-warn" : "bg-bull/10 text-bull",
        )}
      >
        {blocked ? (
          <>
            <AlertTriangle className="size-3" aria-hidden /> New entries blocked — position cap
          </>
        ) : (
          "Entries allowed"
        )}
      </span>
    </div>
  );
}

function Bar({ pct, tone }: { pct: number; tone: "bull" | "bear" | "info" | "warn" }) {
  const color =
    tone === "bear" ? "bg-bear" : tone === "warn" ? "bg-warn" : tone === "info" ? "bg-info" : "bg-bull";
  return (
    <span className="inline-flex h-1 w-14 overflow-hidden rounded-full bg-white/10" aria-hidden>
      <span className={cn("h-full rounded-full", color)} style={{ width: `${pct}%` }} />
    </span>
  );
}

export function AppShell({
  health,
  engineError,
  children,
}: {
  health: EngineHealth | null;
  engineError: string | null;
  children: React.ReactNode;
}) {
  const [mobileOpen, setMobileOpen] = React.useState(false);

  return (
    <div className="flex min-h-screen bg-background">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-border bg-sidebar lg:flex">
        <div className="flex h-14 items-center px-4">
          <Brand />
        </div>
        <Separator />
        <div className="flex-1 overflow-y-auto px-2 py-4">
          <NavLinks />
        </div>
        <div className="border-t border-border px-4 py-3">
          <p className="text-[10px] leading-relaxed text-muted-foreground">
            Paper trading only. No real orders are ever placed.
          </p>
          <p className="mt-1 font-mono text-[10px] text-muted-foreground/60">
            engine {health ? `v${health.version}` : "offline"}
          </p>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-border bg-background/95 px-4 backdrop-blur lg:px-6">
          <Sheet open={mobileOpen} onOpenChange={setMobileOpen}>
            <SheetTrigger asChild>
              <Button
                variant="ghost"
                size="icon"
                className="size-8 lg:hidden"
                aria-label="Open navigation"
              >
                <Menu className="size-4" />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-64 border-border bg-sidebar p-0">
              <SheetHeader className="h-14 flex-row items-center px-4">
                <SheetTitle className="sr-only">Navigation</SheetTitle>
                <Brand />
              </SheetHeader>
              <Separator />
              <div className="px-2 py-4">
                <NavLinks onNavigate={() => setMobileOpen(false)} />
              </div>
            </SheetContent>
          </Sheet>

          <div className="lg:hidden">
            <Brand compact />
          </div>

          <div className="ml-auto flex items-center gap-2">
            <Badge
              variant="outline"
              className="hidden h-6 rounded border-violet-400/30 bg-violet-400/10 px-1.5 font-mono text-[10px] font-semibold tracking-wider text-violet-300 sm:inline-flex"
              title="Account, signals and trades are sample data"
            >
              SAMPLE DATA
            </Badge>
            <Badge
              variant="outline"
              className="hidden h-6 rounded border-bull/25 bg-bull/8 px-1.5 font-mono text-[10px] font-semibold tracking-wider text-bull sm:inline-flex"
            >
              PAPER
            </Badge>
            <EngineChip health={health} />
            <Clock />
          </div>
        </header>

        <RiskStrip />

        {engineError ? (
          <div className="border-b border-bear/25 bg-bear/8 px-4 py-2 text-[12px] text-bear lg:px-6">
            Market data engine unreachable — live prices and candles are paused.{" "}
            <span className="text-bear/70">{engineError}</span> Start it with{" "}
            <code className="rounded bg-black/30 px-1 font-mono text-[11px]">bun run backend</code>.
          </div>
        ) : null}

        <main className="flex-1 px-4 py-5 lg:px-6 lg:py-6">{children}</main>

        <footer className="border-t border-border px-4 py-3 text-[10px] text-muted-foreground lg:px-6">
          Read-only market data from public exchange endpoints. Sample account data is
          clearly labelled. Not financial advice.
        </footer>
      </div>
    </div>
  );
}

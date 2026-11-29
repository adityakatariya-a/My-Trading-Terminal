"use client";

import * as React from "react";
import { CheckCircle2, Database, KeyRound, Plus, ShieldCheck, Sparkles, Wallet } from "lucide-react";

import { PageHeader, SectionTitle } from "@/components/layout/page-header";
import { SegmentedControl } from "@/components/data/table-controls";
import { ProvenanceBadge } from "@/components/data/provenance-badge";
import { MiniStat } from "@/components/data/metric-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  accountConfig,
  aiConfig,
  providerConfigs,
  riskConfig,
  strategyConfigs,
  watchlists,
} from "@/lib/demo/config";
import { DEMO_AS_OF } from "@/lib/demo/provenance";
import { formatDateTimeUtc, formatMoney, formatPercent } from "@/lib/format";
import { cn } from "@/lib/utils";

type Tab = "account" | "risk" | "data" | "strategies" | "ai";

const TABS = [
  { value: "account", label: "Account" },
  { value: "risk", label: "Risk" },
  { value: "data", label: "Data" },
  { value: "strategies", label: "Strategies" },
  { value: "ai", label: "AI" },
];

export function SettingsWorkspace() {
  const [tab, setTab] = React.useState<Tab>("account");

  return (
    <div className="space-y-4">
      <PageHeader
        title="Settings"
        meta={
          <>
            <ProvenanceBadge kind="demo" label="SAMPLE CONFIG" />
            <Badge variant="outline" className="h-5 rounded border-border px-1.5 font-mono text-[10px] text-muted-foreground">
              {formatDateTimeUtc(DEMO_AS_OF)}
            </Badge>
          </>
        }
        description="Account, risk limits, data connections, strategies and AI narration. Settings are read-only in this preview; edits persist once the settings API lands."
      />

      <div className="flex items-center gap-2 overflow-x-auto pb-1">
        <SegmentedControl
          value={tab}
          onChange={(value) => setTab(value as Tab)}
          ariaLabel="Settings sections"
          size="md"
          options={TABS}
        />
        <span className="ml-auto hidden text-[10px] text-muted-foreground sm:inline">
          Changes are not saved in preview
        </span>
      </div>

      {tab === "account" ? <AccountPanel /> : null}
      {tab === "risk" ? <RiskPanel /> : null}
      {tab === "data" ? <DataPanel /> : null}
      {tab === "strategies" ? <StrategiesPanel /> : null}
      {tab === "ai" ? <AiPanel /> : null}
    </div>
  );
}

function Panel({ title, description, icon: Icon, children }: { title: string; description: string; icon: React.ComponentType<{ className?: string }>; children: React.ReactNode }) {
  return (
    <section className="rounded-lg border border-border bg-card">
      <div className="flex items-start gap-2 border-b border-border px-4 py-3">
        <Icon className="mt-0.5 size-4 text-muted-foreground" />
        <SectionTitle title={title} description={description} />
      </div>
      <div className="p-4">{children}</div>
    </section>
  );
}

function Field({ label, children, hint }: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <div className="space-y-1.5">
      <Label className="text-[11px] text-muted-foreground">{label}</Label>
      {children}
      {hint ? <p className="text-[10px] text-muted-foreground/70">{hint}</p> : null}
    </div>
  );
}

function AccountPanel() {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="lg:col-span-2">
        <Panel title="Account" description="Identity and base currency for all reporting." icon={Wallet}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Account name">
              <Input defaultValue={accountConfig.name} className="h-8 bg-surface text-[13px]" />
            </Field>
            <Field label="Owner">
              <Input defaultValue={accountConfig.owner} className="h-8 bg-surface text-[13px]" />
            </Field>
            <Field label="Base currency" hint="USD pairs are analysed; figures convert to INR at the FX layer.">
              <Select value={accountConfig.baseCurrency} disabled>
                <SelectTrigger size="sm" className="h-8 w-full border-border bg-surface text-[13px]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="INR" className="text-[13px]">INR — Indian rupee</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            <Field label="Timezone">
              <Input defaultValue={accountConfig.timezone} className="h-8 bg-surface font-mono text-[13px]" />
            </Field>
            <Field label="Execution mode" hint="Real-money execution is disabled in the MVP.">
              <Select value={accountConfig.executionMode} disabled>
                <SelectTrigger size="sm" className="h-8 w-full border-border bg-surface text-[13px]">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="paper" className="text-[13px]">Paper (simulated)</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            <Field label="Account created">
              <Input defaultValue={formatDateTimeUtc(accountConfig.createdAt)} readOnly className="h-8 bg-surface font-mono text-[12px]" />
            </Field>
          </div>
        </Panel>
      </div>
      <div className="space-y-4">
        <Panel title="Execution" description="How orders are handled." icon={ShieldCheck}>
          <div className="space-y-3">
            <div className="flex items-center justify-between rounded-md border border-bull/25 bg-bull/8 px-3 py-2">
              <span className="inline-flex items-center gap-1.5 text-[12px] text-bull">
                <CheckCircle2 className="size-3.5" aria-hidden /> Paper mode
              </span>
              <Switch checked disabled aria-label="Paper mode" />
            </div>
            <p className="text-[11px] leading-relaxed text-muted-foreground">
              All orders are simulated. Real API keys are never required or stored in the frontend.
            </p>
          </div>
        </Panel>
        <Panel title="Capital" description="Starting balance for the paper account." icon={Wallet}>
          <p className="font-mono text-lg font-semibold">{formatMoney(accountConfig.capitalMinor)}</p>
          <p className="mt-1 text-[11px] text-muted-foreground">Fixed in preview · {formatPercent(riskConfig.riskPerTradeBps / 100, { decimals: 1 })} risk per trade</p>
        </Panel>
      </div>
    </div>
  );
}

function RiskPanel() {
  const rows: Array<{ label: string; value: string; hint: string }> = [
    { label: "Risk per trade", value: formatPercent(riskConfig.riskPerTradeBps / 100, { decimals: 1 }), hint: "Of account equity, inclusive of costs" },
    { label: "Daily loss limit", value: formatMoney(riskConfig.dailyLossLimitMinor), hint: "New entries blocked when reached" },
    { label: "Weekly loss limit", value: formatMoney(riskConfig.weeklyLossLimitMinor), hint: "Hard stop for the week" },
    { label: "Max positions", value: String(riskConfig.maxPositions), hint: "Across the whole book" },
    { label: "Max per symbol", value: String(riskConfig.maxSymbolPositions), hint: "No stacking the same asset" },
    { label: "Minimum R:R", value: `${riskConfig.minRr.toFixed(1)}R`, hint: "At TP2 after costs" },
    { label: "Minimum net edge", value: `${riskConfig.minNetEdgeBps} bps`, hint: "Expected move minus costs" },
    { label: "Maximum spread", value: `${riskConfig.maxSpreadBps} bps`, hint: "Rejects illiquid or gappy books" },
    { label: "Minimum score", value: `${riskConfig.minScore}/100`, hint: "Setup quality gate" },
  ];
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="lg:col-span-2">
        <Panel title="Risk limits" description={`Configuration v${riskConfig.version}, updated ${formatDateTimeUtc(riskConfig.updatedAt)}.`} icon={ShieldCheck}>
          <ul className="divide-y divide-border/70">
            {rows.map((row) => (
              <li key={row.label} className="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0">
                <div>
                  <p className="text-[12px]">{row.label}</p>
                  <p className="text-[10px] text-muted-foreground">{row.hint}</p>
                </div>
                <span className="font-mono text-[12px]">{row.value}</span>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
      <Panel title="Kill switch" description="Halt all new entries immediately." icon={ShieldCheck}>
        <div className="space-y-3">
          <div className={cn("flex items-center justify-between rounded-md border px-3 py-2", riskConfig.killSwitch ? "border-bear/30 bg-bear/10" : "border-border bg-surface/60")}>
            <span className="text-[12px]">Kill switch</span>
            <Switch checked={riskConfig.killSwitch} disabled aria-label="Kill switch" />
          </div>
          <p className="text-[11px] leading-relaxed text-muted-foreground">
            When engaged, the engine stops generating and executing signals until it is cleared
            manually. Open positions are not auto-closed.
          </p>
        </div>
      </Panel>
    </div>
  );
}

function DataPanel() {
  return (
    <div className="space-y-4">
      <Panel title="Data connections" description="Market data, FX and AI providers." icon={Database}>
        <ul className="divide-y divide-border/70">
          {providerConfigs.map((provider) => (
            <li key={provider.name} className="flex flex-col gap-1 py-2.5 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-[12px] font-medium">{provider.name}</span>
                  <Badge variant="outline" className="h-5 rounded border-border px-1.5 text-[10px] capitalize text-muted-foreground">
                    {provider.role}
                  </Badge>
                  <span className={cn("inline-flex items-center gap-1 text-[10px]", provider.status === "connected" ? "text-bull" : provider.status === "degraded" ? "text-warn" : "text-muted-foreground")}>
                    <span className="size-1.5 rounded-full bg-current" aria-hidden />
                    {provider.status.replace("_", " ")}
                  </span>
                </div>
                <p className="mt-0.5 text-[10px] text-muted-foreground">{provider.detail}</p>
              </div>
              <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
                <span className="font-mono">{provider.latencyMs === null ? "—" : `${provider.latencyMs} ms`}</span>
                {provider.requiresKey ? (
                  <Badge variant="outline" className="h-5 rounded border-warn/30 bg-warn/10 px-1.5 text-[10px] text-warn">
                    <KeyRound className="mr-1 size-2.5" aria-hidden /> key required
                  </Badge>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      </Panel>

      <Panel title="Watchlists" description="Universe the scanner evaluates." icon={Database}>
        <ul className="space-y-2">
          {watchlists.map((list) => (
            <li key={list.id} className="rounded-md border border-border bg-surface/50 px-3 py-2">
              <div className="flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-[12px] font-medium">
                  {list.name}
                  <span className="text-[10px] font-normal text-muted-foreground">{list.symbols.length} symbols</span>
                </span>
                <Switch checked={list.enabled} disabled aria-label={`${list.name} enabled`} />
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {list.symbols.map((symbol) => (
                  <span key={symbol} className="rounded border border-border bg-card px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                    {symbol}
                  </span>
                ))}
              </div>
            </li>
          ))}
        </ul>
        <Button size="sm" variant="outline" className="mt-3 h-7 text-[11px]" disabled>
          <Plus className="size-3" /> Add watchlist
        </Button>
      </Panel>
    </div>
  );
}

function StrategiesPanel() {
  return (
    <div className="space-y-4">
      {strategyConfigs.map((strategy) => (
        <section key={strategy.key} className="rounded-lg border border-border bg-card">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-[13px] font-semibold tracking-tight">{strategy.label}</h2>
                <Badge variant="outline" className={cn("h-5 rounded px-1.5 text-[10px]", strategy.enabled ? "border-bull/30 bg-bull/10 text-bull" : "border-border text-muted-foreground")}>
                  {strategy.enabled ? "enabled" : "disabled"}
                </Badge>
              </div>
              <p className="mt-0.5 max-w-2xl text-[11px] text-muted-foreground">{strategy.description}</p>
            </div>
            <div className="flex items-center gap-3">
              <span className="font-mono text-[10px] text-muted-foreground">min score {strategy.minScore}</span>
              <Switch checked={strategy.enabled} disabled aria-label={`${strategy.label} enabled`} />
            </div>
          </div>
          <div className="grid gap-3 p-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border border-border bg-surface/50 px-3 py-2">
              <p className="text-[10px] uppercase tracking-[0.08em] text-muted-foreground">Timeframes</p>
              <p className="mt-1 font-mono text-[12px]">{strategy.timeframes.join(" · ")}</p>
            </div>
            {strategy.params.map((param) => (
              <div key={param.label} className="rounded-md border border-border bg-surface/50 px-3 py-2">
                <p className="text-[10px] uppercase tracking-[0.08em] text-muted-foreground">{param.label}</p>
                <p className="mt-1 font-mono text-[12px]">{param.value}</p>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

function AiPanel() {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <div className="lg:col-span-2">
        <Panel title="AI narration" description="Explains frozen engine context. Never sets risk or generates prices." icon={Sparkles}>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Provider">
              <Input defaultValue={aiConfig.provider} readOnly className="h-8 bg-surface text-[13px]" />
            </Field>
            <Field label="Model">
              <Input defaultValue={aiConfig.model} readOnly className="h-8 bg-surface font-mono text-[12px]" />
            </Field>
            <Field label="Prompt version">
              <Input defaultValue={aiConfig.promptVersion} readOnly className="h-8 bg-surface font-mono text-[12px]" />
            </Field>
            <Field label="Daily request cap" hint={`${aiConfig.requestsToday} of ${aiConfig.dailyCapRequests} used today`}>
              <Input defaultValue={String(aiConfig.dailyCapRequests)} readOnly className="h-8 bg-surface font-mono text-[12px]" />
            </Field>
          </div>
          <div className="mt-4 flex items-center justify-between rounded-md border border-border bg-surface/60 px-3 py-2">
            <div>
              <p className="text-[12px]">Enable AI narration</p>
              <p className="text-[10px] text-muted-foreground">Falls back to a deterministic template when unavailable.</p>
            </div>
            <Switch checked={aiConfig.enabled} disabled aria-label="Enable AI narration" />
          </div>
          <p className="mt-3 text-[10px] leading-relaxed text-muted-foreground">
            Requires LLM_API_KEY on the engine. When the key is absent the panel shows a fallback
            explanation and is labelled as such; it never invents market data.
          </p>
        </Panel>
      </div>
      <div className="space-y-4">
        <Panel title="Budget" description="Monthly LLM spend." icon={Sparkles}>
          <p className="font-mono text-lg font-semibold">{formatMoney(aiConfig.spentMinor)}</p>
          <p className="mt-1 text-[11px] text-muted-foreground">of {formatMoney(aiConfig.monthlyBudgetMinor)} budget</p>
          <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-white/8">
            <div className="h-full rounded-full bg-info" style={{ width: `${(aiConfig.spentMinor / aiConfig.monthlyBudgetMinor) * 100}%` }} />
          </div>
        </Panel>
        <Panel title="Cache" description="Narration cache efficiency." icon={Sparkles}>
          <MiniStat label="Cache hit rate" value={formatPercent(aiConfig.cacheHitRate, { decimals: 0 })} />
          <p className="mt-2 text-[10px] text-muted-foreground">Identical frozen contexts reuse a cached explanation.</p>
        </Panel>
      </div>
    </div>
  );
}

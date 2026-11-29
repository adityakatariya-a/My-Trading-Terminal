import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";

export function MetricCard({
  label,
  value,
  sub,
  tone = "neutral",
  icon: Icon,
  hint,
  className,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "neutral" | "bull" | "bear" | "info";
  icon?: LucideIcon;
  hint?: string;
  className?: string;
}) {
  const toneClass =
    tone === "bull"
      ? "text-bull"
      : tone === "bear"
        ? "text-bear"
        : tone === "info"
          ? "text-info"
          : "text-foreground";

  return (
    <div
      className={cn(
        "group relative flex flex-col justify-between gap-3 rounded-lg border border-border bg-card p-4 transition-colors hover:border-white/15",
        className,
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <p className="text-[11px] font-medium uppercase tracking-[0.08em] text-muted-foreground">
          {label}
        </p>
        {Icon ? (
          <Icon className="size-3.5 shrink-0 text-muted-foreground/60" aria-hidden />
        ) : null}
      </div>
      <div className="space-y-1">
        <p className={cn("font-mono text-xl font-semibold tracking-tight tnum", toneClass)}>
          {value}
        </p>
        {sub ? (
          <p className="text-[11px] text-muted-foreground">{sub}</p>
        ) : null}
      </div>
      {hint ? (
        <p className="text-[10px] text-muted-foreground/70">{hint}</p>
      ) : null}
    </div>
  );
}

export function MiniStat({
  label,
  value,
  tone = "neutral",
}: {
  label: string;
  value: string;
  tone?: "neutral" | "bull" | "bear" | "info" | "warn";
}) {
  const toneClass =
    tone === "bull"
      ? "text-bull"
      : tone === "bear"
        ? "text-bear"
        : tone === "info"
          ? "text-info"
          : tone === "warn"
            ? "text-warn"
            : "text-foreground";
  return (
    <div className="rounded-md border border-border bg-surface/60 px-3 py-2">
      <p className="text-[10px] uppercase tracking-[0.08em] text-muted-foreground">
        {label}
      </p>
      <p className={cn("mt-1 font-mono text-sm font-medium tnum", toneClass)}>{value}</p>
    </div>
  );
}

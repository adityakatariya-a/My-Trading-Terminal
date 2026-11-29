import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type Provenance =
  | "demo"
  | "live"
  | "delayed"
  | "historical"
  | "derived"
  | "unavailable";

const STYLES: Record<Provenance, string> = {
  demo: "border-violet-400/30 bg-violet-400/10 text-violet-300",
  live: "border-bull/30 bg-bull/10 text-bull",
  delayed: "border-warn/30 bg-warn/10 text-warn",
  historical: "border-info/30 bg-info/10 text-info",
  derived: "border-info/30 bg-info/10 text-info",
  unavailable: "border-bear/30 bg-bear/10 text-bear",
};

const LABELS: Record<Provenance, string> = {
  demo: "SAMPLE",
  live: "LIVE",
  delayed: "DELAYED",
  historical: "HISTORICAL",
  derived: "DERIVED",
  unavailable: "UNAVAILABLE",
};

export function ProvenanceBadge({
  kind,
  label,
  className,
}: {
  kind: Provenance;
  label?: string;
  className?: string;
}) {
  return (
    <Badge
      variant="outline"
      className={cn(
        "h-5 rounded px-1.5 font-mono text-[10px] font-semibold tracking-wider",
        STYLES[kind],
        className,
      )}
    >
      {label ?? LABELS[kind]}
    </Badge>
  );
}

export function DirectionBadge({ direction }: { direction: "long" | "short" }) {
  const long = direction === "long";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded px-1.5 py-0.5 font-mono text-[11px] font-semibold tracking-wide",
        long ? "bg-bull/12 text-bull" : "bg-bear/12 text-bear",
      )}
    >
      <span aria-hidden>{long ? "▲" : "▼"}</span>
      {long ? "LONG" : "SHORT"}
    </span>
  );
}

const STATUS_STYLES: Record<string, string> = {
  active: "border-bull/30 bg-bull/10 text-bull",
  executed: "border-info/30 bg-info/10 text-info",
  expired: "border-white/12 bg-white/5 text-muted-foreground",
  invalidated: "border-bear/30 bg-bear/10 text-bear",
  watching: "border-warn/30 bg-warn/10 text-warn",
  no_trade: "border-white/12 bg-white/5 text-muted-foreground",
  open: "border-bull/30 bg-bull/10 text-bull",
  closed: "border-white/12 bg-white/5 text-muted-foreground",
  take_profit: "border-bull/30 bg-bull/10 text-bull",
  stop_loss: "border-bear/30 bg-bear/10 text-bear",
  manual: "border-info/30 bg-info/10 text-info",
};

export function StatusBadge({ status }: { status: string }) {
  const label = status.replace("_", " ").toUpperCase();
  return (
    <Badge
      variant="outline"
      className={cn(
        "h-5 rounded px-1.5 font-mono text-[10px] font-semibold tracking-wider",
        STATUS_STYLES[status] ?? "border-white/12 bg-white/5 text-muted-foreground",
      )}
    >
      {label}
    </Badge>
  );
}

export function ScorePill({ score }: { score: number }) {
  const tone =
    score >= 80
      ? "border-bull/35 bg-bull/10 text-bull"
      : score >= 70
        ? "border-info/35 bg-info/10 text-info"
        : score >= 60
          ? "border-warn/35 bg-warn/10 text-warn"
          : "border-white/12 bg-white/5 text-muted-foreground";
  return (
    <span
      className={cn(
        "inline-flex h-6 min-w-8 items-center justify-center rounded border px-1.5 font-mono text-xs font-semibold",
        tone,
      )}
      title={`Setup quality score ${score}/100`}
    >
      {score}
    </span>
  );
}

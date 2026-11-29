import { Badge } from "@/components/ui/badge";
import type { DataStatus } from "@/lib/engine/types";

const STYLES: Record<DataStatus, string> = {
  live: "border-emerald-500/40 bg-emerald-500/10 text-emerald-400",
  delayed: "border-amber-500/40 bg-amber-500/10 text-amber-400",
  historical: "border-sky-500/40 bg-sky-500/10 text-sky-400",
  unavailable: "border-red-500/40 bg-red-500/10 text-red-400",
};

export function DataStatusBadge({
  status,
  cached = false,
}: {
  status: DataStatus;
  cached?: boolean;
}) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <Badge variant="outline" className={STYLES[status]}>
        {status.toUpperCase()}
      </Badge>
      {cached ? (
        <Badge variant="outline" className="border-white/10 text-zinc-400">
          CACHED
        </Badge>
      ) : null}
    </span>
  );
}

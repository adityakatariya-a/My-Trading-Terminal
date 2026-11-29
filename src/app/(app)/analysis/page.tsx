import Link from "next/link";
import { ArrowRight, CandlestickChart } from "lucide-react";

import { PageHeader } from "@/components/layout/page-header";
import { ProvenanceBadge } from "@/components/data/provenance-badge";
import { EmptyState } from "@/components/data/empty-state";
import { getTicker } from "@/lib/engine/server";
import { CHART_SYMBOLS, symbolName } from "@/lib/demo/analysis";
import { formatCompact, formatPrice } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function AnalysisIndexPage() {
  const results = await Promise.all(
    CHART_SYMBOLS.map(async (symbol) => ({
      symbol,
      result: await getTicker(symbol),
    })),
  );

  const available = results.filter((item) => item.result.ok);

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI analysis"
        meta={<ProvenanceBadge kind="live" label="LIVE QUOTES" />}
        description="Open a symbol to see live candles, indicators, market structure, levels, the deterministic trade plan and the AI narration of the frozen context."
      />

      {available.length === 0 ? (
        <EmptyState
          icon={CandlestickChart}
          title="Market data unavailable"
          description="No provider returned a valid quote. Symbols are listed without prices rather than filled with placeholders."
        />
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {results.map(({ symbol, result }) => {
          const quote = result.ok ? result.data : null;
          return (
            <Link
              key={symbol}
              href={`/analysis/${symbol}`}
              className="group flex flex-col gap-3 rounded-lg border border-border bg-card p-4 transition-colors hover:border-white/15 focus-visible:ring-2 focus-visible:ring-ring/60 focus-visible:outline-none"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-mono text-[13px] font-medium group-hover:text-primary">{symbol}</p>
                  <p className="text-[11px] text-muted-foreground">{symbolName(symbol)}</p>
                </div>
                <ArrowRight className="size-3.5 text-muted-foreground/60 transition-transform group-hover:translate-x-0.5 group-hover:text-foreground" />
              </div>
              {quote ? (
                <>
                  <p className="font-mono text-lg font-semibold tnum">
                    {formatPrice(quote.last)}
                  </p>
                  <div className="flex items-center justify-between gap-2 text-[10px] text-muted-foreground">
                    <span className="font-mono">spread {quote.spread_bps.toFixed(2)} bps</span>
                    <span className="font-mono">{quote.volume_24h !== null ? formatCompact(quote.volume_24h) : "—"} vol</span>
                  </div>
                  <div className="flex items-center justify-between">
                    <ProvenanceBadge kind={quote.data_status} />
                    <span className="text-[10px] text-muted-foreground">{quote.provider}</span>
                  </div>
                </>
              ) : (
                <div className="space-y-1">
                  <p className="font-mono text-lg text-muted-foreground">—</p>
                  <p className="text-[10px] text-bear">No verified quote</p>
                  <ProvenanceBadge kind="unavailable" />
                </div>
              )}
            </Link>
          );
        })}
      </div>

      <p className="text-[10px] text-muted-foreground">
        {available.length} of {results.length} symbols quoted. Missing symbols are shown as
        unavailable, never with fabricated prices. Percentages are computed from the candle window
        on the detail page.
      </p>
    </div>
  );
}

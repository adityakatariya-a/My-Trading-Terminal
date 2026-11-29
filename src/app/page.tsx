import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { DataStatusBadge } from "@/components/data-status-badge";
import {
  getCandles,
  getEngineHealth,
  getTicker,
  getWatchlist,
} from "@/lib/engine/server";
import type { Candle, ProviderState } from "@/lib/engine/types";

export const dynamic = "force-dynamic";

const SYMBOL = "BTC-USD";
const TIMEFRAME = "1m";

export default async function Home() {
  const [health, ticker, candles, watchlist] = await Promise.all([
    getEngineHealth(),
    getTicker(SYMBOL),
    getCandles(SYMBOL, TIMEFRAME, 200),
    getWatchlist(),
  ]);

  const engineDown =
    !health.ok &&
    (health.code === "ENGINE_UNAVAILABLE" || health.code === "ENGINE_TIMEOUT");
  const engineStatus = health.ok ? health.data.status : "offline";

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b border-border">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="grid size-9 place-items-center rounded-lg bg-emerald-500/15 font-mono text-sm font-bold text-emerald-400">
              TI
            </div>
            <div>
              <p className="text-sm font-semibold leading-tight">
                Trading Intelligence
              </p>
              <p className="text-xs text-muted-foreground">
                Market data foundation · phase 0
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Badge
              variant="outline"
              className="border-emerald-500/30 text-emerald-400"
            >
              PAPER MODE
            </Badge>
            <span className="inline-flex items-center gap-2 rounded-full border border-border px-3 py-1 text-xs">
              <span
                className={`size-1.5 rounded-full ${
                  engineStatus === "ok"
                    ? "bg-emerald-400"
                    : engineStatus === "degraded"
                      ? "bg-amber-400"
                      : "bg-red-400"
                }`}
              />
              <span className="capitalize text-muted-foreground">
                engine {engineStatus}
              </span>
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
        {engineDown ? (
          <Alert variant="destructive">
            <AlertTitle>Analysis engine is not reachable</AlertTitle>
            <AlertDescription>
              Start it with <code className="font-mono">bun run backend</code> and
              refresh. No market data is shown because it is never fabricated.
            </AlertDescription>
          </Alert>
        ) : null}

        <div className="grid gap-4 lg:grid-cols-3">
          <Card>
            <CardHeader>
              <CardDescription>Engine health</CardDescription>
              <CardTitle className="flex items-center gap-2 text-base">
                {health.ok ? (
                  <>
                    <span
                      className={`size-2 rounded-full ${
                        health.data.status === "ok"
                          ? "bg-emerald-400"
                          : "bg-amber-400"
                      }`}
                    />
                    {health.data.status === "ok" ? "Operational" : "Degraded"}
                  </>
                ) : (
                  <>
                    <span className="size-2 rounded-full bg-red-400" />
                    Offline
                  </>
                )}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {health.ok ? (
                <>
                  <Row
                    label="Postgres"
                    value={
                      health.data.database.status === "ok"
                        ? `ok · ${health.data.database.latency_ms ?? "?"} ms`
                        : "unreachable"
                    }
                    tone={
                      health.data.database.status === "ok" ? "good" : "bad"
                    }
                  />
                  <Row
                    label="LLM narration"
                    value={health.data.llm_configured ? "configured" : "not configured"}
                    tone={health.data.llm_configured ? "good" : "muted"}
                  />
                  <Row label="Execution" value="paper only" tone="muted" />
                  <Separator />
                  <div className="space-y-2">
                    {health.data.providers.map((provider) => (
                      <ProviderRow key={provider.provider} provider={provider} />
                    ))}
                  </div>
                  <p className="text-xs text-muted-foreground">
                    engine v{health.data.version} · checked{" "}
                    {formatTime(health.data.time)}
                  </p>
                </>
              ) : (
                <p className="text-muted-foreground">
                  {health.message} ({health.code})
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <CardDescription>{SYMBOL} spot</CardDescription>
                  <CardTitle className="mt-1 text-2xl tabular-nums">
                    {ticker.ok ? formatPrice(ticker.data.last) : "—"}
                    <span className="ml-1 text-sm font-normal text-muted-foreground">
                      USD
                    </span>
                  </CardTitle>
                </div>
                {ticker.ok ? (
                  <DataStatusBadge
                    status={ticker.data.data_status}
                    cached={ticker.data.cached}
                  />
                ) : (
                  <DataStatusBadge status="unavailable" />
                )}
              </div>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {ticker.ok ? (
                <>
                  <div className="grid grid-cols-2 gap-3">
                    <Metric
                      label="Bid"
                      value={formatPrice(ticker.data.bid)}
                    />
                    <Metric
                      label="Ask"
                      value={formatPrice(ticker.data.ask)}
                    />
                    <Metric
                      label="Spread"
                      value={`${ticker.data.spread_bps.toFixed(2)} bps`}
                    />
                    <Metric
                      label="24h volume"
                      value={
                        ticker.data.volume_24h !== null
                          ? formatCompact(ticker.data.volume_24h)
                          : "n/a"
                      }
                    />
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {ticker.data.provider} · fetched {formatTime(ticker.data.fetched_at)}
                    {ticker.data.cache_age_seconds !== null
                      ? ` · cache ${ticker.data.cache_age_seconds.toFixed(1)}s`
                      : ""}
                  </p>
                </>
              ) : (
                <p className="text-muted-foreground">
                  {ticker.message} ({ticker.code})
                </p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardDescription>Data integrity</CardDescription>
              <CardTitle className="text-base">
                {candles.ok
                  ? `${candles.data.candles.length} candles verified`
                  : "No verified series"}
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-sm">
              {candles.ok ? (
                <>
                  <Row
                    label="Provider"
                    value={candles.data.provider}
                    tone="muted"
                  />
                  <Row
                    label="Timeframe"
                    value={candles.data.timeframe}
                    tone="muted"
                  />
                  <Row
                    label="Last candle"
                    value={formatTime(
                      candles.data.candles.at(-1)?.open_time ??
                        candles.data.fetched_at,
                    )}
                    tone="muted"
                  />
                  <Row
                    label="Warnings"
                    value={
                      candles.data.warnings.length === 0
                        ? "none"
                        : String(candles.data.warnings.length)
                    }
                    tone={candles.data.warnings.length === 0 ? "good" : "warn"}
                  />
                  {candles.data.warnings.length > 0 ? (
                    <ul className="space-y-1 rounded-md border border-amber-500/20 bg-amber-500/5 p-2 text-xs text-amber-300/90">
                      {candles.data.warnings.map((warning) => (
                        <li key={warning}>{warning}</li>
                      ))}
                    </ul>
                  ) : null}
                </>
              ) : (
                <p className="text-muted-foreground">
                  {candles.message} ({candles.code})
                </p>
              )}
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <div className="flex items-start justify-between gap-4">
              <div>
                <CardTitle className="text-base">
                  {SYMBOL} · {TIMEFRAME} OHLCV
                </CardTitle>
                <CardDescription>
                  Verified exchange candles, newest first. Times in UTC.
                </CardDescription>
              </div>
              {candles.ok ? (
                <DataStatusBadge
                  status={candles.data.data_status}
                  cached={candles.data.cached}
                />
              ) : null}
            </div>
          </CardHeader>
          <CardContent>
            {candles.ok ? (
              <CandleTable candles={candles.data.candles.slice(-10).reverse()} />
            ) : (
              <p className="text-sm text-muted-foreground">
                Candles are unavailable. Nothing is substituted.
              </p>
            )}
          </CardContent>
        </Card>

        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle className="text-base">Data provenance</CardTitle>
              <CardDescription>
                Every payload is labelled. Mock data is never served as market
                data.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-sm text-muted-foreground">
              <p>
                <span className="font-medium text-foreground">LIVE</span> —
                fetched from the exchange within two candle intervals.
              </p>
              <p>
                <span className="font-medium text-foreground">DELAYED</span> —
                verified but older than the live threshold.
              </p>
              <p>
                <span className="font-medium text-foreground">HISTORICAL</span>{" "}
                — stored or backtest data, never presented as real-time.
              </p>
              <p>
                <span className="font-medium text-foreground">UNAVAILABLE</span>{" "}
                — no provider returned valid data; the UI shows nothing.
              </p>
              <Separator className="my-2" />
              <p className="text-xs">
                Fees, spread and slippage are not applied at this layer. They
                are applied by the analysis and paper-trading engine.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Configured watchlist</CardTitle>
              <CardDescription>
                {watchlist.ok ? watchlist.data.note : "Watchlist unavailable."}
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {watchlist.ok
                ? watchlist.data.symbols.map((symbol) => (
                    <Badge
                      key={symbol}
                      variant="outline"
                      className="font-mono text-xs"
                    >
                      {symbol}
                    </Badge>
                  ))
                : null}
            </CardContent>
          </Card>
        </div>

        <footer className="border-t border-border pt-4 text-xs text-muted-foreground">
          Read-only market data from public exchange endpoints. Paper trading
          only; no orders are executed. Not financial advice.
        </footer>
      </main>
    </div>
  );
}

function CandleTable({ candles }: { candles: Candle[] }) {
  if (candles.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        No candles returned for this request.
      </p>
    );
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Time (UTC)</TableHead>
          <TableHead className="text-right">Open</TableHead>
          <TableHead className="text-right">High</TableHead>
          <TableHead className="text-right">Low</TableHead>
          <TableHead className="text-right">Close</TableHead>
          <TableHead className="text-right">Volume</TableHead>
          <TableHead className="text-right">State</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {candles.map((candle) => {
          const up = candle.close >= candle.open;
          return (
            <TableRow key={candle.open_time}>
              <TableCell className="font-mono text-xs text-muted-foreground">
                {formatTime(candle.open_time)}
              </TableCell>
              <TableCell className="text-right font-mono text-xs">
                {formatPrice(candle.open)}
              </TableCell>
              <TableCell className="text-right font-mono text-xs">
                {formatPrice(candle.high)}
              </TableCell>
              <TableCell className="text-right font-mono text-xs">
                {formatPrice(candle.low)}
              </TableCell>
              <TableCell
                className={`text-right font-mono text-xs ${
                  up ? "text-emerald-400" : "text-red-400"
                }`}
              >
                {formatPrice(candle.close)}
              </TableCell>
              <TableCell className="text-right font-mono text-xs text-muted-foreground">
                {formatCompact(candle.volume)}
              </TableCell>
              <TableCell className="text-right text-xs text-muted-foreground">
                {candle.is_final ? "final" : "forming"}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

function ProviderRow({ provider }: { provider: ProviderState }) {
  const tone =
    provider.status === "ok"
      ? "bg-emerald-400"
      : provider.status === "error"
        ? "bg-red-400"
        : "bg-zinc-500";
  return (
    <div className="flex items-center justify-between gap-3 text-xs">
      <span className="flex items-center gap-2 capitalize text-muted-foreground">
        <span className={`size-1.5 rounded-full ${tone}`} />
        {provider.provider}
      </span>
      <span className="text-right text-muted-foreground">
        {provider.status}
        {provider.latency_ms !== null ? ` · ${provider.latency_ms} ms` : ""}
      </span>
    </div>
  );
}

function Row({
  label,
  value,
  tone = "muted",
}: {
  label: string;
  value: string;
  tone?: "good" | "bad" | "warn" | "muted";
}) {
  const color =
    tone === "good"
      ? "text-emerald-400"
      : tone === "bad"
        ? "text-red-400"
        : tone === "warn"
          ? "text-amber-400"
          : "text-muted-foreground";
  return (
    <div className="flex items-center justify-between gap-3">
      <span className="text-muted-foreground">{label}</span>
      <span className={`text-right ${color}`}>{value}</span>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-muted/30 px-3 py-2">
      <p className="text-[11px] uppercase tracking-wide text-muted-foreground">
        {label}
      </p>
      <p className="mt-0.5 font-mono text-sm">{value}</p>
    </div>
  );
}

function formatPrice(value: number): string {
  const digits = value >= 1000 ? 2 : value >= 1 ? 4 : 6;
  return new Intl.NumberFormat("en-US", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(value);
}

function formatCompact(value: number): string {
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(value);
}

function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "unknown";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "UTC",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

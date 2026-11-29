import "server-only";

import type {
  CandleSeries,
  EngineHealth,
  EngineErrorBody,
  MarketOverview,
  MarketPairs,
  MarketStatus,
  ProviderState,
  ReferenceList,
  StreamTick,
  TickerQuote,
  Watchlist,
} from "@/lib/engine/types";

const ENGINE_URL = (process.env.ENGINE_URL ?? "http://127.0.0.1:8000").replace(
  /\/+$/,
  "",
);
const ENGINE_TOKEN = process.env.ENGINE_API_TOKEN;
const REQUEST_TIMEOUT_MS = 12_000;

export type EngineResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; code: string; message: string };

function failure(
  status: number,
  code: string,
  message: string,
): { ok: false; status: number; code: string; message: string } {
  return { ok: false, status, code, message };
}

async function engineGet<T>(
  path: string,
  params?: Record<string, string | number | boolean | undefined>,
): Promise<EngineResult<T>> {
  const url = new URL(`${ENGINE_URL}/api/v1/${path.replace(/^\/+/, "")}`);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined) url.searchParams.set(key, String(value));
  }

  const headers: Record<string, string> = { accept: "application/json" };
  if (ENGINE_TOKEN) headers["x-engine-token"] = ENGINE_TOKEN;

  let response: Response;
  try {
    response = await fetch(url, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch (error) {
    const timedOut = error instanceof Error && error.name === "TimeoutError";
    return timedOut
      ? failure(504, "ENGINE_TIMEOUT", "The analysis engine timed out.")
      : failure(
          503,
          "ENGINE_UNAVAILABLE",
          "The analysis engine is not reachable.",
        );
  }

  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return failure(
      502,
      "ENGINE_BAD_RESPONSE",
      "The analysis engine returned an unexpected response.",
    );
  }

  let body: unknown;
  try {
    body = await response.json();
  } catch {
    return failure(
      502,
      "ENGINE_BAD_RESPONSE",
      "The analysis engine returned invalid JSON.",
    );
  }

  if (!response.ok) {
    const parsed = body as Partial<EngineErrorBody> | null;
    const code =
      typeof parsed?.error?.code === "string"
        ? parsed.error.code
        : "ENGINE_ERROR";
    const message =
      typeof parsed?.error?.message === "string"
        ? parsed.error.message
        : `The analysis engine responded with HTTP ${response.status}.`;
    return failure(response.status, code, message);
  }

  return { ok: true, data: body as T };
}

export function getEngineHealth(): Promise<EngineResult<EngineHealth>> {
  return engineGet<EngineHealth>("health");
}

export function getTicker(symbol: string): Promise<EngineResult<TickerQuote>> {
  return engineGet<TickerQuote>("market/ticker", { symbol });
}

export function getCandles(
  symbol: string,
  timeframe = "1m",
  limit = 200,
): Promise<EngineResult<CandleSeries>> {
  return engineGet<CandleSeries>("market/candles", { symbol, timeframe, limit });
}

export function getProviderStates(
  probe = false,
): Promise<EngineResult<{ providers: ProviderState[]; version: string }>> {
  return engineGet<{ providers: ProviderState[]; version: string }>(
    "market/providers",
    { probe },
  );
}

export function getWatchlist(): Promise<EngineResult<Watchlist>> {
  return engineGet<Watchlist>("market/watchlist");
}

export function getMarketOverview(
  symbols?: string[],
): Promise<EngineResult<MarketOverview>> {
  return engineGet<MarketOverview>("market/overview", {
    symbols: symbols?.length ? symbols.join(",") : undefined,
  });
}

export function getMarketPairs(limit = 100): Promise<EngineResult<MarketPairs>> {
  return engineGet<MarketPairs>("market/pairs", { limit });
}

export function getMarketReference(
  limit = 25,
): Promise<EngineResult<ReferenceList>> {
  return engineGet<ReferenceList>("market/reference", { limit });
}

export function getMarketStatus(
  probe = false,
): Promise<EngineResult<MarketStatus>> {
  return engineGet<MarketStatus>("market/status", { probe });
}

export function getMarketLive(): Promise<EngineResult<StreamTick[]>> {
  return engineGet<StreamTick[]>("market/live");
}

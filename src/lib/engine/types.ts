export type DataStatus = "live" | "delayed" | "historical" | "unavailable";

export type ProviderHealthStatus = "ok" | "error" | "unknown";

export interface Candle {
  open_time: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  is_final: boolean;
}

export interface CandleSeries {
  symbol: string;
  timeframe: string;
  timeframe_seconds: number;
  provider: string;
  data_status: DataStatus;
  cached: boolean;
  cache_age_seconds: number | null;
  fetched_at: string;
  candles: Candle[];
  warnings: string[];
}

export interface TickerQuote {
  symbol: string;
  provider: string;
  data_status: DataStatus;
  cached: boolean;
  cache_age_seconds: number | null;
  fetched_at: string;
  bid: number;
  ask: number;
  last: number;
  volume_24h: number | null;
  spread: number;
  spread_bps: number;
  warnings: string[];
}

export interface ProviderState {
  provider: string;
  status: ProviderHealthStatus;
  latency_ms: number | null;
  checked_at: string;
  error: string | null;
  supported_timeframes: string[];
}

export interface DatabaseHealth {
  status: "ok" | "error";
  latency_ms: number | null;
  error: string | null;
}

export interface EngineHealth {
  status: "ok" | "degraded";
  version: string;
  time: string;
  database: DatabaseHealth;
  providers: ProviderState[];
  llm_configured: boolean;
  execution_mode: "paper";
}

export interface Watchlist {
  symbols: string[];
  source: "configured";
  note: string;
}

export interface EngineErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown> | null;
  };
  data_status?: DataStatus;
}

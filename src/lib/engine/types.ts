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

export type ConnectionStatus =
  | "connected"
  | "connecting"
  | "disconnected"
  | "error"
  | "disabled";

export interface MarketQuote {
  symbol: string;
  exchange: string;
  exchange_symbol: string;
  base_asset: string;
  quote_asset: string;
  last: number;
  bid: number;
  ask: number;
  spread: number;
  spread_bps: number;
  volume_24h: number | null;
  change_24h_pct: number | null;
  data_status: DataStatus;
  is_realtime: boolean;
  source: "websocket" | "rest" | string;
  fetched_at: string;
  age_seconds: number;
  notes: string[];
}

export interface UnavailableQuote {
  symbol: string;
  reason: string;
}

export interface MarketOverview {
  generated_at: string;
  quotes: MarketQuote[];
  unavailable: UnavailableQuote[];
  stream_enabled: boolean;
}

export interface ConnectionHealth {
  provider: string;
  kind: "websocket" | "rest";
  status: ConnectionStatus;
  connected: boolean;
  url: string | null;
  last_message_at: string | null;
  last_message_age_seconds: number | null;
  reconnects: number;
  messages: number;
  errors: number;
  last_error: string | null;
}

export interface ProviderStatus {
  provider: string;
  kind: "exchange" | "aggregator";
  status: ProviderHealthStatus;
  latency_ms: number | null;
  checked_at: string | null;
  error: string | null;
  supported_timeframes: string[];
  used_weight_1m: number | null;
  limit_weight_1m: number | null;
  notes: string[];
}

export interface MarketStatus {
  generated_at: string;
  streaming_enabled: boolean;
  connections: ConnectionHealth[];
  providers: ProviderStatus[];
}

export interface MarketPair {
  symbol: string;
  exchange_symbol: string;
  base_asset: string;
  quote_asset: string;
  exchange: string;
  status: string;
}

export interface MarketPairs {
  exchange: string;
  fetched_at: string;
  pairs: MarketPair[];
}

export interface ReferenceCoin {
  coingecko_id: string;
  symbol: string;
  name: string;
  price_usd: number | null;
  market_cap_usd: number | null;
  market_cap_rank: number | null;
  change_24h_pct: number | null;
  volume_24h_usd: number | null;
  image_url: string | null;
  fetched_at: string;
  data_status: DataStatus;
  notes: string[];
}

export interface ReferenceList {
  source: string;
  fetched_at: string;
  data_status: DataStatus;
  coins: ReferenceCoin[];
}

export interface StreamTick {
  symbol: string;
  exchange: string;
  bid: number;
  ask: number;
  last: number;
  spread_bps: number;
  event_time: string;
  received_at: string;
  data_status: DataStatus;
}

export interface EngineErrorBody {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown> | null;
  };
  data_status?: DataStatus;
}

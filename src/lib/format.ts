/**
 * Deterministic formatters.
 *
 * These deliberately avoid `Intl.NumberFormat` for numbers so that server and
 * client render byte-identical strings (no hydration drift, no locale variance).
 * Dates are formatted in a fixed timezone with fixed month names for the same
 * reason.
 */

export const CURRENCY_SYMBOL: Record<string, string> = {
  INR: "₹",
  USD: "$",
};

export type Currency = "INR" | "USD";

function groupDigits(integerPart: string, currency: Currency): string {
  const negative = integerPart.startsWith("-");
  const digits = negative ? integerPart.slice(1) : integerPart;

  let grouped: string;
  if (currency === "INR" && digits.length > 3) {
    const head = digits.slice(0, -3);
    const tail = digits.slice(-3);
    const parts: string[] = [];
    for (let end = head.length; end > 0; end -= 2) {
      parts.unshift(head.slice(Math.max(0, end - 2), end));
    }
    grouped = `${parts.join(",")},${tail}`;
  } else {
    grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }

  return negative ? `-${grouped}` : grouped;
}

/** Money is stored in minor units (paise/cents) everywhere. */
export function formatMoney(
  minorUnits: number,
  currency: Currency = "INR",
  options: { decimals?: number; sign?: boolean; compact?: boolean } = {},
): string {
  const { decimals = 2, sign = false, compact = false } = options;
  const negative = minorUnits < 0;
  const abs = Math.abs(minorUnits) / 100;

  if (compact && abs >= 100_000) {
    const lakhs = abs / 100_000;
    const body = lakhs >= 100 ? `${(lakhs / 100).toFixed(2)}Cr` : `${lakhs.toFixed(2)}L`;
    return `${negative ? "-" : sign ? "+" : ""}${CURRENCY_SYMBOL[currency]}${body}`;
  }

  const fixed = abs.toFixed(decimals);
  const [integerPart, fractionPart] = fixed.split(".");
  const grouped = groupDigits(integerPart, currency);
  const body = fractionPart ? `${grouped}.${fractionPart}` : grouped;
  const prefix = negative ? "-" : sign ? "+" : "";
  return `${prefix}${CURRENCY_SYMBOL[currency]}${body}`;
}

/** Prices arrive as decimal strings from the engine; render without float maths. */
export function formatPrice(value: number | string, digits?: number): string {
  const numeric = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(numeric)) return "—";
  const places =
    digits ?? (Math.abs(numeric) >= 1000 ? 2 : Math.abs(numeric) >= 1 ? 4 : 6);
  const fixed = Math.abs(numeric).toFixed(places);
  const [integerPart, fractionPart] = fixed.split(".");
  const grouped = groupDigits(integerPart, "USD");
  return `${numeric < 0 ? "-" : ""}${grouped}${fractionPart ? `.${fractionPart}` : ""}`;
}

export function formatPercent(
  value: number,
  options: { decimals?: number; sign?: boolean } = {},
): string {
  const { decimals = 2, sign = false } = options;
  const prefix = value > 0 && sign ? "+" : "";
  return `${prefix}${value.toFixed(decimals)}%`;
}

export function formatSignedMoney(
  minorUnits: number,
  currency: Currency = "INR",
): string {
  if (minorUnits === 0) return formatMoney(0, currency);
  return formatMoney(minorUnits, currency, { sign: true });
}

export function formatCompact(value: number): string {
  const abs = Math.abs(value);
  const prefix = value < 0 ? "-" : "";
  if (abs >= 1_000_000_000) return `${prefix}${(abs / 1_000_000_000).toFixed(2)}B`;
  if (abs >= 1_000_000) return `${prefix}${(abs / 1_000_000).toFixed(2)}M`;
  if (abs >= 1_000) return `${prefix}${(abs / 1_000).toFixed(2)}K`;
  return `${prefix}${abs.toFixed(2)}`;
}

export function formatRatio(value: number | string, decimals = 2): string {
  const numeric = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(numeric)) return "—";
  return numeric.toFixed(decimals);
}

const MONTHS = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
] as const;

function pad(value: number): string {
  return value < 10 ? `0${value}` : String(value);
}

/** ISO timestamp → "29 Nov 2026, 13:05 UTC" (deterministic). */
export function formatDateTimeUtc(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return `${pad(date.getUTCDate())} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}, ${pad(
    date.getUTCHours(),
  )}:${pad(date.getUTCMinutes())} UTC`;
}

export function formatDateUtc(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return `${pad(date.getUTCDate())} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}`;
}

export function formatTimeUtc(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())} UTC`;
}

export function formatDuration(totalSeconds: number): string {
  const abs = Math.max(0, Math.floor(totalSeconds));
  if (abs < 60) return `${abs}s`;
  if (abs < 3600) return `${Math.floor(abs / 60)}m ${abs % 60}s`;
  const hours = Math.floor(abs / 3600);
  const minutes = Math.floor((abs % 3600) / 60);
  return `${hours}h ${minutes}m`;
}

/** Signed R multiple, e.g. "+1.42R". */
export function formatR(value: number): string {
  if (!Number.isFinite(value)) return "—";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}R`;
}

export function pnlTone(value: number): "bull" | "bear" | "neutral" {
  if (value > 0) return "bull";
  if (value < 0) return "bear";
  return "neutral";
}

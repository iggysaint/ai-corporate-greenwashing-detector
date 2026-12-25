import type { MarketId } from "./api/types";

/** Mirrors app/services/sec_service.py::TICKER_REGEX (applied after upper-casing). */
const SEC_TICKER = /^[A-Z0-9.-]{1,10}$/;
/** Mirrors app/services/gse_service.py::normalize_gse_ticker. */
const GSE_TICKER = /^[A-Z0-9]{1,10}$/;

export type ValidationResult = { ok: true; value: string } | { ok: false; error: string };

export function normalizeTicker(raw: string): string {
  return raw.trim().toUpperCase();
}

export function validateTicker(raw: string, market: MarketId): ValidationResult {
  const value = normalizeTicker(raw);
  if (!value) return { ok: false, error: "Enter a ticker symbol." };
  if (market === "gh_gse") {
    return GSE_TICKER.test(value)
      ? { ok: true, value }
      : { ok: false, error: "GSE tickers are 1–10 letters or digits (e.g. MTNGH)." };
  }
  return SEC_TICKER.test(value)
    ? { ok: true, value }
    : { ok: false, error: "US tickers are 1–10 letters, digits, dots or hyphens (e.g. AAPL, BRK.B)." };
}

export function isMarketId(value: string | null | undefined): value is MarketId {
  return value === "us_sec" || value === "gh_gse";
}

const MAX_URL_LENGTH = 2048;

/**
 * Client-side sanity check for user-supplied report URLs. This is a usability guard only;
 * the backend remains the security boundary (SSRF protection, extension and size checks).
 */
export function validateReportUrl(raw: string): ValidationResult {
  const value = raw.trim();
  if (!value) return { ok: false, error: "Enter the public URL of an annual or sustainability report." };
  let parsed: URL;
  try {
    parsed = new URL(value);
  } catch {
    return { ok: false, error: "Enter a complete URL beginning with https://" };
  }
  if (parsed.protocol !== "https:" && parsed.protocol !== "http:") {
    return { ok: false, error: "Only http(s) URLs are accepted." };
  }
  if (parsed.username || parsed.password) {
    return { ok: false, error: "URLs containing credentials are not accepted." };
  }
  if (!parsed.hostname.includes(".")) {
    return { ok: false, error: "Use a publicly reachable host name." };
  }
  // Accents and other scripts take up to nine times their length in an address, so what counts is the encoded one
  if (parsed.href.length > MAX_URL_LENGTH) {
    return { ok: false, error: "This link is too long. Look for a shorter link to the same report." };
  }
  return { ok: true, value: parsed.href };
}

/** The year a report covers: 2024, FY2024, or two years in a row such as 2023/24. Spaces are ignored. */
export function validateReportingPeriod(raw: string): ValidationResult {
  const value = raw.replace(/\s+/g, "").toUpperCase();
  if (!value) return { ok: true, value: "" };
  const [, first, second] = /^(?:FY)?(\d{4})(?:[/-](\d{4}|\d{2}))?$/.exec(value) ?? [];
  const from = Number(first);
  // Reports can be named after a financial year that ends next year
  if (!first || from < 1990 || from > new Date().getFullYear() + 1 || (second && !String(from + 1).endsWith(second))) {
    return { ok: false, error: "Enter the year the report covers, such as 2024, FY2024 or 2023/24." };
  }
  return { ok: true, value };
}

/** Only render external links whose scheme is http(s); anything else is shown as plain text. */
export function safeExternalUrl(raw: string | null | undefined): string | null {
  if (!raw) return null;
  try {
    const parsed = new URL(raw);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? parsed.toString() : null;
  } catch {
    return null;
  }
}

/**
 * Minimal typed HTTP client for the FastAPI backend.
 *
 * - Base URL comes from NEXT_PUBLIC_API_BASE_URL (public by design: the browser calls the API directly,
 *   and the backend's CORS_ALLOW_ORIGINS must include this frontend's origin).
 * - Every request has a timeout and accepts an external AbortSignal.
 * - Failures are never swallowed: callers always receive an ApiError describing what happened.
 */

import type { BackendErrorBody, ValidationIssue } from "./types";

const DEFAULT_BASE_URL = "http://127.0.0.1:8000";

/** Standard lookups (company metadata, listings, history). */
export const STANDARD_TIMEOUT_MS = 60_000;

function readTimeout(raw: string | undefined, fallback: number): number {
  const parsed = raw ? Number.parseInt(raw, 10) : Number.NaN;
  return Number.isFinite(parsed) && parsed >= 60_000 ? parsed : fallback;
}

/**
 * Full assessments download and parse a filing/report and evaluate every claim; on a cold backend this
 * can take several minutes. Configurable, never below 60 s.
 */
export const ANALYSIS_TIMEOUT_MS = readTimeout(process.env.NEXT_PUBLIC_ANALYSIS_TIMEOUT_MS, 300_000);

export function getApiBaseUrl(): string {
  const raw = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  const base = raw && raw.length > 0 ? raw : DEFAULT_BASE_URL;
  return base.replace(/\/+$/, "");
}

export type ApiErrorKind = "http" | "network" | "timeout" | "aborted" | "parse";

export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  /** HTTP status, or 0 when no response was received. */
  readonly status: number;
  /** Machine-readable `error` code from the backend's exception handlers, when provided. */
  readonly code: string | null;
  /** Field-level problems from FastAPI request validation (422), when provided. */
  readonly issues: ValidationIssue[];
  readonly url: string;

  constructor(init: {
    kind: ApiErrorKind;
    message: string;
    status?: number;
    code?: string | null;
    issues?: ValidationIssue[];
    url: string;
  }) {
    super(init.message);
    this.name = "ApiError";
    this.kind = init.kind;
    this.status = init.status ?? 0;
    this.code = init.code ?? null;
    this.issues = init.issues ?? [];
    this.url = init.url;
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError;
}

export type QueryValue = string | number | boolean | null | undefined;

export interface RequestOptions {
  method?: "GET" | "POST";
  query?: Record<string, QueryValue>;
  signal?: AbortSignal;
  timeoutMs?: number;
}

/** Encode one path segment (tickers, claim IDs) so user input can never alter the route. */
export function seg(value: string): string {
  return encodeURIComponent(value);
}

export function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const url = new URL(`${getApiBaseUrl()}${path.startsWith("/") ? path : `/${path}`}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null) continue;
      const str = String(value).trim();
      if (str.length === 0) continue;
      url.searchParams.set(key, str);
    }
  }
  return url.toString();
}

function messageFromBody(body: BackendErrorBody | null, status: number): {
  message: string;
  issues: ValidationIssue[];
} {
  if (body && typeof body.detail === "string" && body.detail.trim()) {
    return { message: body.detail, issues: [] };
  }
  if (body && Array.isArray(body.detail)) {
    const issues = body.detail;
    const text = issues
      .map((i) => {
        const field = (i.loc ?? []).filter((p) => p !== "query" && p !== "path" && p !== "body").join(".");
        return field ? `${field}: ${i.msg ?? "invalid value"}` : (i.msg ?? "invalid value");
      })
      .join("; ");
    return { message: text || "The request was rejected by validation.", issues };
  }
  return { message: `The server responded with HTTP ${status}.`, issues: [] };
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", query, signal, timeoutMs = STANDARD_TIMEOUT_MS } = options;
  const url = buildUrl(path, query);

  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener("abort", onExternalAbort, { once: true });
  }

  let response: Response;
  let text: string;
  try {
    response = await fetch(url, {
      method,
      headers: { Accept: "application/json" },
      signal: controller.signal,
      cache: "no-store",
    });
    text = await response.text(); // inside the try: connections also drop halfway through a reply
  } catch (err) {
    if (timedOut) {
      throw new ApiError({
        kind: "timeout",
        message: `The request did not complete within ${Math.round(timeoutMs / 1000)} seconds.`,
        url,
      });
    }
    if (controller.signal.aborted) {
      throw new ApiError({ kind: "aborted", message: "The request was cancelled.", url });
    }
    throw new ApiError({
      kind: "network",
      message:
        `Could not reach the API at ${getApiBaseUrl()}. Is it running, and does CORS_ALLOW_ORIGINS include this site?` +
        (err instanceof Error && err.message ? ` (${err.message})` : ""),
      url,
    });
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onExternalAbort);
  }

  let body: unknown = null;
  if (text.length > 0) {
    try {
      body = JSON.parse(text);
    } catch {
      if (response.ok) {
        throw new ApiError({
          kind: "parse",
          status: response.status,
          message: "The server returned a response that is not valid JSON.",
          url,
        });
      }
    }
  }

  if (!response.ok) {
    const errorBody = (body && typeof body === "object" ? body : null) as BackendErrorBody | null;
    const { message, issues } = messageFromBody(errorBody, response.status);
    throw new ApiError({
      kind: "http",
      status: response.status,
      code: errorBody && typeof errorBody.error === "string" ? errorBody.error : null,
      message,
      issues,
      url,
    });
  }

  return body as T;
}

/** What went wrong and what to do about it, in plain words. The backend's own message is included when useful. */
export function describeError(error: unknown): { title: string; message: string } {
  if (!isApiError(error)) {
    return { title: "Something unexpected happened", message: error instanceof Error ? error.message : String(error) };
  }
  switch (error.kind) {
    case "network":
      return {
        title: "Can't reach the analysis server",
        message: "Check your connection and try again. If the server has just been started, give it a minute.",
      };
    case "timeout":
      return {
        title: "This is taking too long",
        message: "Long reports can exceed the time limit. Try again: the server keeps the parts it already finished.",
      };
    case "aborted":
      return { title: "Stopped", message: "You stopped this request." };
    case "parse":
      return { title: "The server sent an unreadable reply", message: "Try again in a moment." };
    case "http":
      break;
  }
  const byCode: Record<string, { title: string; message: string }> = {
    gse_document_source_required: {
      title: "A report link is needed",
      message: "There is no verified report on file for this selection. Paste a link to one of the company's public reports.",
    },
    ssrf_security_violation: {
      title: "That link can't be used",
      message: "It points to a private or internal address. Use the public web link to the report.",
    },
    security_validation_error: { title: "That link can't be used", message: error.message },
    rate_limited: { title: "Too many requests", message: error.message },
    server_busy: { title: "The server is busy", message: error.message },
  };
  if (error.code && byCode[error.code]) return byCode[error.code];

  switch (error.status) {
    case 400:
    case 422:
      return { title: "Check what you entered", message: error.message };
    case 404:
      return { title: "Not found", message: `${error.message} Check the ticker and the market.` };
    case 502:
      return { title: "The source document couldn't be read", message: error.message };
    case 503:
      return { title: "The data source isn't responding", message: `${error.message} Try again in a moment.` };
    default:
      return { title: "The server hit a problem", message: error.message };
  }
}

/**
 * The user's own results, kept in this browser (localStorage). Nothing here is sent anywhere.
 * Every stored result is an unmodified backend response.
 */

import type { EsgScoreBreakdown, MarketId } from "./api/types";
import { isMarketId } from "./validation";

export const LIBRARY_KEY = "substantia.library.v1";
export const MAX_SAVED = 25;

export interface SavedResult {
  id: string;
  savedAt: string;
  data: EsgScoreBreakdown;
}

export function resultId(data: EsgScoreBreakdown): string {
  return `${data.market}:${data.ticker}:${data.source?.document_id ?? "unknown"}`;
}

/** What was read. A document's id changes when its year or type gets another label; its address doesn't. */
const addressOf = (data: EsgScoreBreakdown) => `${data.market}:${data.ticker}:${data.source?.url || resultId(data)}`;

/** Newest first; assessing the same document again replaces its earlier entry. */
export function addResult(list: SavedResult[], data: EsgScoreBreakdown, savedAt: string): SavedResult[] {
  const id = resultId(data);
  return [{ id, savedAt, data }, ...list.filter((r) => r.id !== id && addressOf(r.data) !== addressOf(data))].slice(0, MAX_SAVED);
}

export function resultsFor(list: SavedResult[], market: MarketId, ticker: string): SavedResult[] {
  return list.filter((r) => r.data.market === market && r.data.ticker === ticker);
}

function isSaved(value: unknown): value is SavedResult {
  if (!value || typeof value !== "object") return false;
  const v = value as Partial<SavedResult>;
  const d = v.data as Partial<EsgScoreBreakdown> | undefined;
  return (
    typeof v.id === "string" &&
    typeof v.savedAt === "string" &&
    !!d &&
    isMarketId(d.market) &&
    typeof d.ticker === "string" &&
    Array.isArray(d.claim_scores)
  );
}

/** Storage can be edited, truncated or written by an older version: keep only entries that still make sense. */
export function parseLibrary(raw: string | null): SavedResult[] {
  if (!raw) return [];
  try {
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed.filter(isSaved).slice(0, MAX_SAVED) : [];
  } catch {
    return [];
  }
}

export function readLibrary(): SavedResult[] {
  try {
    return parseLibrary(window.localStorage.getItem(LIBRARY_KEY));
  } catch {
    return [];
  }
}

/** Write the list, dropping the oldest results if the browser runs out of room. */
export function writeLibrary(list: SavedResult[]): void {
  for (let keep = list.length; keep >= 0; keep--) {
    try {
      window.localStorage.setItem(LIBRARY_KEY, JSON.stringify(list.slice(0, keep)));
      return;
    } catch {
      /* quota exceeded or storage blocked: try with fewer */
    }
  }
}

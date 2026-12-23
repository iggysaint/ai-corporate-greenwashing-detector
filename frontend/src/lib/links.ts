import type { MarketId } from "./api/types";

export type CompanyView = "score" | "claims";

/** Address of a company workspace. The company, the chosen result and the open claim all live in the URL. */
export function companyHref(
  market: MarketId,
  ticker: string,
  extra: { view?: CompanyView; doc?: string | null; claim?: string | null } = {},
): string {
  const q = new URLSearchParams({ market, ticker });
  if (extra.doc) q.set("doc", extra.doc);
  if (extra.view && extra.view !== "score") q.set("view", extra.view);
  if (extra.claim) q.set("claim", extra.claim);
  return `/company?${q}`;
}

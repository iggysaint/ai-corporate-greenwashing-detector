/** Typed wrappers for the FastAPI routes the interface uses. Each returns exactly what the backend sends. */

import { ANALYSIS_TIMEOUT_MS, request, seg } from "./client";
import type {
  DocumentSourceType,
  EsgScoreBreakdown,
  GseCompanyDetailResponse,
  GseCompanyListResponse,
  HealthResponse,
  MarketId,
  SecCompany,
  SecLatestFilingResponse,
} from "./types";

const V1 = "/api/v1";

type Opts = { signal?: AbortSignal };

/** Which Ghana report to assess. An empty selection lets the backend use its most recent verified report. */
export interface ReportSelection {
  sourceUrl?: string | null;
  sourceType?: DocumentSourceType | null;
  reportingPeriod?: string | null;
}

export const api = {
  /** Free hosting puts an idle server to sleep; waking it can take about a minute. */
  health: (o: Opts = {}) => request<HealthResponse>("/health", { ...o, timeoutMs: 90_000 }),

  secCompany: (ticker: string, o: Opts = {}) => request<SecCompany>(`${V1}/companies/${seg(ticker)}`, o),

  secLatestFiling: (ticker: string, o: Opts = {}) =>
    request<SecLatestFilingResponse>(`${V1}/companies/${seg(ticker)}/filings/latest`, o),

  gseCompanies: (o: Opts = {}) => request<GseCompanyListResponse>(`${V1}/gse/companies`, o),

  gseCompany: (ticker: string, o: Opts = {}) =>
    request<GseCompanyDetailResponse>(`${V1}/gse/companies/${seg(ticker)}`, o),
};

export function assess(
  market: MarketId,
  ticker: string,
  report: ReportSelection = {},
  o: Opts = {},
): Promise<EsgScoreBreakdown> {
  if (market === "us_sec") {
    return request<EsgScoreBreakdown>(`${V1}/companies/${seg(ticker)}/score/breakdown`, {
      ...o,
      timeoutMs: ANALYSIS_TIMEOUT_MS,
    });
  }
  return request<EsgScoreBreakdown>(`${V1}/gse/companies/${seg(ticker)}/score/breakdown`, {
    ...o,
    query: {
      source_url: report.sourceUrl,
      source_type: report.sourceUrl ? report.sourceType : null,
      reporting_period: report.reportingPeriod,
    },
    timeoutMs: ANALYSIS_TIMEOUT_MS,
  });
}

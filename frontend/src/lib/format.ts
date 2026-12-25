import type { AssessmentCategory, ConfidenceLevel, DocumentSourceType, EsgScoreBreakdown, MarketId, PillarKey } from "./api/types";

export const MARKETS: Record<MarketId, { name: string; exchange: string }> = {
  us_sec: { name: "United States", exchange: "US market (SEC filings)" },
  gh_gse: { name: "Ghana", exchange: "Ghana Stock Exchange" },
};

export const PILLARS: PillarKey[] = ["environmental", "social", "governance"];

const PILLAR_LABEL: Record<string, string> = {
  environmental: "Environmental",
  social: "Social",
  governance: "Governance",
};

export const pillarLabel = (group: string): string => PILLAR_LABEL[group] ?? "Other";

/** Strongest backing first. "Insufficient evidence" is last because it is not on the scale at all. */
export const VERDICTS: AssessmentCategory[] = [
  "supported",
  "partially_supported",
  "unsubstantiated",
  "inconsistent",
  "insufficient_evidence",
];

export const VERDICT: Record<AssessmentCategory, { label: string; meaning: string; text: string; fill: string }> = {
  supported: {
    label: "Backed",
    meaning: "The report contains evidence that supports this claim.",
    text: "text-supported",
    fill: "bg-supported",
  },
  partially_supported: {
    label: "Partly backed",
    meaning: "The report supports part of this claim, with a limit or a gap.",
    text: "text-partial",
    fill: "bg-partial",
  },
  unsubstantiated: {
    label: "Not shown",
    meaning: "The report touches on this but doesn't establish it. That doesn't make the claim false.",
    text: "text-unsub",
    fill: "bg-unsub",
  },
  inconsistent: {
    label: "Contradicted",
    meaning: "Something in the report conflicts with this claim. Read both in context.",
    text: "text-inconsistent",
    fill: "bg-inconsistent",
  },
  insufficient_evidence: {
    label: "No evidence",
    meaning: "Nothing else in the report relates to this claim, so it can't be tested. It is left out of the score.",
    text: "text-unassessed",
    fill: "hatch",
  },
};

export const CONFIDENCE: Record<ConfidenceLevel, string> = {
  high: "High",
  medium: "Medium",
  low: "Low",
  insufficient: "Not enough data",
};

export const DOCUMENT_TYPE: Record<DocumentSourceType, string> = {
  sec_10k: "Annual filing (10-K)",
  annual_report: "Annual report",
  sustainability_report: "Sustainability report",
  integrated_report: "Integrated report",
  investor_presentation: "Investor presentation",
  unknown: "Document",
};

export const CLAIM_TYPE: Record<string, string> = {
  achievement: "Achievement",
  target: "Target",
  current_state: "Current state",
  policy: "Policy",
  general: "General statement",
};

export function humanize(value: string): string {
  const s = value.replace(/[_-]+/g, " ").trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/** Null stays null, so callers must say "no score" explicitly instead of showing a zero. */
export function formatScore(value: number | null | undefined): string | null {
  if (value === null || value === undefined || Number.isNaN(value)) return null;
  return Number.isInteger(value) ? String(value) : value.toFixed(1);
}

/** Below this many scored claims, one claim can change the score a lot. */
export const FEW_CLAIMS = 10;

/** How many claims a score rests on, when that is few enough to need a warning. Otherwise null. */
export function fewClaims(d: EsgScoreBreakdown): number | null {
  if (formatScore(d.esg_integrity_score) === null) return null;
  const scored = d.claim_scores.filter((c) => c.assessment !== "insufficient_evidence" && c.category_group.toLowerCase() in PILLAR_LABEL).length;
  return scored < FEW_CLAIMS ? scored : null;
}

export function formatPercent(value: number | null | undefined): string | null {
  const s = formatScore(value);
  return s === null ? null : `${s}%`;
}

export function formatSigned(value: number): string {
  if (value === 0) return "0";
  return `${value > 0 ? "+" : "−"}${formatScore(Math.abs(value))}`;
}

/** Dates arrive as YYYY-MM-DD, or as text such as "unknown" that must not be dressed up as a date. */
export function formatDate(value: string | null | undefined): string | null {
  if (!value || !/^\d{4}-\d{2}-\d{2}/.test(value)) return null;
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return null;
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" }).format(d);
}

export function formatElapsed(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}

export const plural = (n: number, one: string, many = `${one}s`): string => `${n} ${n === 1 ? one : many}`;

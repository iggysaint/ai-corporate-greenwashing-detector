"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { AssessmentCategory, ClaimScoreDetail, EsgScoreBreakdown } from "@/lib/api/types";
import { CLAIM_TYPE, CONFIDENCE, formatScore, formatSigned, humanize, pillarLabel, plural, VERDICT, VERDICTS } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ClaimPair } from "../claim-pair";
import { Button, Field, SelectField, VerdictMark } from "../ui";

const pageOf = (id: string | null): string | null => /^page_(\d+)$/.exec(id ?? "")?.[1] ?? null;

/** Browsers open a PDF at a page when the address ends in #page=N. */
function pageHref(url: string | null | undefined, id: string | null): string | null {
  const page = pageOf(id);
  return url && page ? `${url.split("#")[0]}#page=${page}` : null;
}

const RELATION: Record<string, string> = {
  supporting: "Supports the claim",
  qualifying: "Limits the claim",
  contextual: "Gives context",
  contradictory: "Conflicts with the claim",
  contradicting: "Conflicts with the claim",
};

function sectionLabel(id: string): string {
  if (id === "full_report") return "from the report";
  const page = pageOf(id);
  if (page) return `page ${page}`;
  const item = /^item_(\w+)$/.exec(id);
  return item ? `from Item ${item[1].toUpperCase()}` : `from ${humanize(id).toLowerCase()}`;
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex justify-between gap-6 border-t border-desk-deep py-2">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="nums text-right font-semibold">{value}</dd>
    </div>
  );
}

function ClaimDetail({ claim, documentUrl }: { claim: ClaimScoreDetail; documentUrl: string | null }) {
  const claimPage = pageHref(documentUrl, claim.claim_section_id);
  const excluded = claim.assessment === "insufficient_evidence";
  return (
    <article className="space-y-8" aria-label="Selected claim">
      <ClaimPair
        claim={claim.claim_text}
        verdict={claim.assessment}
        passages={claim.referenced_evidence.map((e, i) => ({
          id: `${e.evidence_id}-${i}`,
          quote: e.quote,
          note: `${RELATION[e.relationship] ?? humanize(e.relationship)}, ${sectionLabel(e.section_id)}. Relevance ${e.relevance_score.toFixed(2)} of 1.`,
          href: pageHref(documentUrl, e.section_id),
        }))}
        source={claimPage ? { href: claimPage, label: `Open page ${pageOf(claim.claim_section_id)}` } : undefined}
      >
        <p className="mt-1 max-w-prose text-ink-soft">{VERDICT[claim.assessment].meaning}</p>
      </ClaimPair>
      {claim.referenced_evidence.length > 0 ? (
        <p className="-mt-5 text-sm text-ink-soft">
          Highlighted words appear in both the claim and the passage. Open the page and read around the passage before relying on it.
        </p>
      ) : null}

      <div className="grid gap-8 md:grid-cols-2">
        <section>
          <h3 className="text-lg font-bold">Why this verdict</h3>
          <p className="mt-2 break-words">{claim.reasoning.replace(/^\[[^\]]*\]\s*/, "").replace(/\bin (?:section )?(page \d+)/g, "on $1")}</p>
          {claim.caveats.length > 0 ? (
            <>
              <h4 className="mt-4 font-semibold">Limits noted</h4>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {claim.caveats.map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </>
          ) : null}
        </section>
        <section>
          <h3 className="text-lg font-bold">How it counts</h3>
          <dl className="mt-2">
            <Row label="Claim score" value={excluded ? "Left out" : `${formatScore(claim.claim_score)} / 100`} />
            {!excluded && claim.assessment !== "inconsistent" ? (
              <Row
                label="Starting point and evidence quality"
                value={`${formatScore(claim.base_score)} ${formatSigned(claim.evidence_quality_adjustment)}`}
              />
            ) : null}
            <Row label="Weight in its pillar" value={claim.included_in_score ? String(Number(claim.effective_weight.toFixed(2))) : "Not counted"} />
            <Row label="Pillar" value={`${pillarLabel(claim.category_group)} (${humanize(claim.category).toLowerCase()})`} />
            <Row label="Kind of claim" value={CLAIM_TYPE[claim.claim_type] ?? humanize(claim.claim_type)} />
            <Row label="Gives a number or deadline" value={claim.is_quantified ? "Yes" : "No"} />
            <Row label="Priority topic for the sector" value={claim.sector_priority_match ? "Yes" : "No"} />
            <Row label="Confidence in this verdict" value={claim.confidence ? CONFIDENCE[claim.confidence] : "Not reported"} />
          </dl>
          {claim.quality_adjustment_reasons.length > 0 ? (
            <details className="mt-3">
              <summary className="cursor-pointer font-semibold">Scoring notes</summary>
              <ul className="mt-2 space-y-1 text-sm">
                {claim.quality_adjustment_reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </details>
          ) : null}
        </section>
      </div>
    </article>
  );
}

export function Claims({
  data,
  selectedId,
  onSelect,
}: {
  data: EsgScoreBreakdown;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
}) {
  const [query, setQuery] = useState("");
  const [pillar, setPillar] = useState("");
  const [verdict, setVerdict] = useState<"" | AssessmentCategory>("");
  const claims = data.claim_scores;
  const list = useRef<HTMLUListElement>(null);
  const back = useRef<HTMLButtonElement>(null);
  const last = useRef(selectedId);

  // On phones the list and the open claim take turns, and what is hidden loses the keyboard's place: move it along.
  // On wide screens nothing is hidden, so neither line does anything.
  useEffect(() => {
    const before = last.current;
    last.current = selectedId;
    if (selectedId && !before) back.current?.focus({ preventScroll: true });
    if (before && !selectedId) list.current?.querySelector<HTMLElement>(`[data-claim="${CSS.escape(before)}"]`)?.focus();
  }, [selectedId]);

  const shown = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return claims
      .filter(
        (c) =>
          (!pillar || c.category_group === pillar) &&
          (!verdict || c.assessment === verdict) &&
          (!needle || c.claim_text.toLowerCase().includes(needle) || c.category.includes(needle)),
      )
      .sort((a, b) => b.materiality_weight - a.materiality_weight || a.claim_id.localeCompare(b.claim_id));
  }, [claims, pillar, verdict, query]);

  if (claims.length === 0) {
    return <p className="py-8">No sustainability claims were found in this document, so there is nothing to check.</p>;
  }

  const chosen = claims.find((c) => c.claim_id === selectedId) ?? null;
  const detail = chosen ?? shown[0] ?? null;
  const groups = [...new Set(claims.map((c) => c.category_group))].sort();

  return (
    <div className="grid gap-8 lg:grid-cols-[21rem_minmax(0,1fr)] lg:gap-10">
      {/* On phones the list and the open claim take turns; from lg up they sit side by side */}
      <section aria-label="Claims" className={cn(chosen && "hidden lg:block")}>
        <div className="grid grid-cols-2 gap-2">
          <Field label="Search claims" className="col-span-2" type="search" value={query} onChange={(e) => setQuery(e.target.value)} />
          <SelectField label="Pillar" hideLabel value={pillar} onChange={(e) => setPillar(e.target.value)}>
            <option value="">All pillars</option>
            {groups.map((g) => (
              <option key={g} value={g}>
                {pillarLabel(g)}
              </option>
            ))}
          </SelectField>
          <SelectField label="Verdict" hideLabel value={verdict} onChange={(e) => setVerdict(e.target.value as "" | AssessmentCategory)}>
            <option value="">All verdicts</option>
            {VERDICTS.map((v) => (
              <option key={v} value={v}>
                {VERDICT[v].label}
              </option>
            ))}
          </SelectField>
        </div>
        <p role="status" className="mt-3 text-sm text-ink-soft">
          {shown.length === claims.length ? plural(claims.length, "claim") : `${shown.length} of ${plural(claims.length, "claim")}`}, heaviest first
        </p>
        <ul ref={list} className="mt-2 border-t border-ink lg:max-h-[70vh] lg:overflow-y-auto">
          {shown.map((c) => {
            const current = detail?.claim_id === c.claim_id;
            return (
              <li key={c.claim_id} className="border-b border-desk-deep">
                <button
                  type="button"
                  data-claim={c.claim_id}
                  aria-current={current ? "true" : undefined}
                  onClick={() => onSelect(c.claim_id)}
                  className={cn("flex w-full gap-3 px-3 py-3 text-left hover:bg-desk focus-visible:-outline-offset-2", current && "lg:bg-desk")}
                >
                  <VerdictMark value={c.assessment} className="mt-1" />
                  <span>
                    <span className="sr-only">{VERDICT[c.assessment].label}: </span>
                    <span className="doc line-clamp-3 leading-snug">{c.claim_text}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        {shown.length === 0 ? (
          <div className="py-4">
            <p>No claims match.</p>
            <Button
              variant="quiet"
              className="px-0"
              onClick={() => {
                setQuery("");
                setPillar("");
                setVerdict("");
              }}
            >
              Clear filters
            </Button>
          </div>
        ) : null}
      </section>
      <div className={cn("min-w-0", !chosen && "hidden lg:block")}>
        <Button ref={back} variant="quiet" className="mb-3 px-0 lg:hidden" onClick={() => onSelect(null)}>
          Back to all claims
        </Button>
        {detail ? <ClaimDetail key={detail.claim_id} claim={detail} documentUrl={data.source?.url ?? null} /> : null}
      </div>
    </div>
  );
}

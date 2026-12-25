"use client";

import Link from "next/link";
import type { ClaimScoreDetail, EsgScoreBreakdown } from "@/lib/api/types";
import { CONFIDENCE, fewClaims, formatPercent, formatScore, humanize, pillarLabel, PILLARS, plural, VERDICT, VERDICTS } from "@/lib/format";
import { companyHref } from "@/lib/links";
import { Ruler } from "../ruler";
import { textLink, VerdictMark } from "../ui";

type Factor = { claim?: ClaimScoreDetail; text?: string };

/**
 * The backend's factor list, shown in the words used elsewhere on the page. Entries about a claim end with its
 * ID; entries that repeat a figure already on this page are skipped.
 */
function factors(items: string[], claims: ClaimScoreDetail[]): Factor[] {
  return items.flatMap((text): Factor[] => {
    const id = /\[(claim_[\w.:-]+)\]/.exec(text)?.[1];
    const claim = id ? claims.find((c) => c.claim_id === id) : undefined;
    if (claim) return [{ claim }];
    return /^(All evaluations were|\d+ claim\(s\) could|No assessable claims for)/.test(text) ? [] : [{ text }];
  });
}

function headline(d: EsgScoreBreakdown): string {
  const total = d.claim_scores.length;
  if (total === 0) return "No sustainability claims were found in this document.";
  const backed = d.claim_scores.filter((c) => c.assessment === "supported" || c.assessment === "partially_supported").length;
  const unchecked = d.claim_scores.filter((c) => c.assessment === "insufficient_evidence").length;
  const first = total === 1
    ? `The only claim found is ${backed ? "at least partly" : "not"} backed by other passages in the document.`
    : `${backed === 0 ? "None" : backed} of the ${plural(total, "claim")} found ${backed === 1 ? "is" : "are"} at least partly backed by other passages in the document.`;
  return unchecked ? `${first} ${unchecked === 1 ? "One has" : `${unchecked} have`} no related evidence at all.` : first;
}

export function Score({ data, onSelectClaim }: { data: EsgScoreBreakdown; onSelectClaim: (id: string) => void }) {
  const score = formatScore(data.esg_integrity_score);
  const few = fewClaims(data);
  const doc = data.source?.document_id;
  const claimHref = (id: string) => companyHref(data.market, data.ticker, { doc, view: "claims", claim: id });
  const counts: Record<string, number> = {};
  for (const c of data.claim_scores) counts[c.assessment] = (counts[c.assessment] ?? 0) + 1;
  const pillarScore = { environmental: data.environmental_score, social: data.social_score, governance: data.governance_score };
  const profile = data.materiality_summary?.matched_sector_profile;

  return (
    <div className="space-y-14">
      <section className="grid gap-x-12 gap-y-6 md:grid-cols-[auto_1fr] md:items-end">
        <div>
          <h2 className="font-semibold">ESG Integrity Score</h2>
          {score !== null ? (
            <p className="mt-1 leading-none">
              <span className="nums text-[6.5rem] leading-[0.85] font-bold tracking-tighter">{score}</span>
              <span className="ml-2 text-lg text-ink-soft">out of 100</span>
            </p>
          ) : (
            <p className="mt-1 text-3xl font-bold">Not enough data</p>
          )}
        </div>
        <div className="max-w-[60ch]">
          <p className="text-xl leading-snug font-semibold">{headline(data)}</p>
          {score === null ? (
            <p className="mt-2">
              A score needs at least {data.methodology_details?.min_assessable_claims ?? 3} claims that can be checked, and related evidence for at least{" "}
              {data.methodology_details?.min_evidence_coverage ?? 50}% of the claims. This is a gap in the evidence, not a low score.
            </p>
          ) : null}
          {few !== null ? (
            <p className="mt-2 font-semibold text-unsub">
              This score rests on only {plural(few, "claim")}, so a single claim can change it a lot. Treat it with caution.
            </p>
          ) : null}
          <p className="mt-2 text-sm text-ink-soft">{data.disclaimer}</p>
        </div>
      </section>

      <section aria-labelledby="ruler-title">
        <h2 id="ruler-title" className="text-xl font-bold">
          Where each claim lands
        </h2>
        <p className="mt-1 mb-5 max-w-[70ch] text-ink-soft">
          Every mark is one claim. Further right means better backed by the document, and taller marks count for more. The dark line is the pillar&apos;s score.
        </p>
        <Ruler
          onSelect={onSelectClaim}
          rows={PILLARS.map((p) => ({
            label: pillarLabel(p),
            score: pillarScore[p],
            claims: data.claim_scores.filter((c) => c.category_group === p),
          }))}
        />
        <ul className="mt-4 flex flex-wrap gap-x-7 gap-y-2">
          {VERDICTS.map((v) => (
            <li key={v} className="flex items-center gap-1.5">
              <VerdictMark value={v} />
              {VERDICT[v].label} <span className="nums font-bold">{counts[v] ?? 0}</span>
            </li>
          ))}
        </ul>
        {data.unmapped_claims > 0 ? (
          <p className="mt-2 text-sm text-ink-soft">
            {plural(data.unmapped_claims, "claim")} didn&apos;t fit a pillar and {data.unmapped_claims === 1 ? "isn't" : "aren't"} scored.
          </p>
        ) : null}
      </section>

      <section aria-labelledby="trust-title">
        <h2 id="trust-title" className="text-xl font-bold">
          How much to rely on this
        </h2>
        <dl className="mt-4 grid gap-x-10 gap-y-6 sm:grid-cols-3">
          <div>
            <dt className="font-semibold">Confidence: {CONFIDENCE[data.confidence]}</dt>
            <dd className="mt-1 text-ink-soft">
              Reflects how many claims could be checked. It never goes above Medium, because claims are checked by fixed rules rather than a human reader.
            </dd>
          </div>
          <div>
            <dt className="font-semibold">
              Evidence found for <span className="nums">{formatPercent(data.evidence_coverage)}</span> of claims
            </dt>
            <dd className="mt-1 text-ink-soft">A relevant passage was found. It may support the claim, limit it or conflict with it.</dd>
          </div>
          <div>
            <dt className="font-semibold">
              {data.substantiation_rate === null ? "No claims could be checked" : <>At least partly backed: <span className="nums">{formatPercent(data.substantiation_rate)}</span></>}
            </dt>
            <dd className="mt-1 text-ink-soft">The share of checked environmental, social and governance claims, each counted once.</dd>
          </div>
        </dl>
      </section>

      <div className="grid gap-10 md:grid-cols-2">
        {[
          { title: "What strengthens the score", items: data.main_positive_factors, none: "Nothing stood out." },
          { title: "What to ask about", items: data.main_concerns, none: "No concerns were raised." },
        ].map((g) => {
          const list = factors(g.items, data.claim_scores);
          return (
            <section key={g.title}>
              <h2 className="text-xl font-bold">{g.title}</h2>
              {list.length === 0 ? <p className="mt-3 text-ink-soft">{g.none}</p> : null}
              <ul className="mt-3">
                {list.map((f, i) => (
                  <li key={i} className="border-t border-desk-deep py-3">
                    {f.claim ? (
                      <Link href={claimHref(f.claim.claim_id)} className="group flex gap-3">
                        <VerdictMark value={f.claim.assessment} className="mt-1.5" />
                        <span>
                          <span className="doc line-clamp-3 text-lg leading-snug group-hover:underline">{f.claim.claim_text}</span>
                          <span className="text-sm text-ink-soft">
                            {VERDICT[f.claim.assessment].label}, {pillarLabel(f.claim.category_group).toLowerCase()}
                          </span>
                        </span>
                      </Link>
                    ) : (
                      f.text
                    )}
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
      </div>

      <p className="text-sm text-ink-soft">
        Method version {data.methodology_version}.{" "}
        {typeof profile === "string" ? `Weighted using the ${humanize(profile).toLowerCase()} sector's priority topics. ` : "No sector weighting applied. "}
        <Link href="/methodology" className={textLink}>
          How the score works
        </Link>
      </p>
    </div>
  );
}

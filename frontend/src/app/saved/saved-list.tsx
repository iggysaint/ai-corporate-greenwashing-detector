"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { DOCUMENT_TYPE, fewClaims, formatDate, formatScore, MARKETS, plural } from "@/lib/format";
import { companyHref } from "@/lib/links";
import { MAX_SAVED } from "@/lib/library";
import { Button, ButtonLink, Loading, textLink } from "@/components/ui";
import { useWorkspace } from "@/components/workspace";

export function SavedList() {
  const { ready, saved, remove, clear } = useWorkspace();
  const [confirming, setConfirming] = useState(false);
  // Next.js keeps this page as it was when the user leaves it. "Remove all" must not still be one click away on return
  useEffect(() => () => setConfirming(false), []);
  if (!ready) return <Loading>Opening your saved results</Loading>;
  if (saved.length === 0) {
    return (
      <div className="mt-4">
        <p className="mb-6 max-w-[60ch] text-lg">Every report you assess is saved here automatically, in this browser only. You haven&apos;t assessed one yet.</p>
        <ButtonLink href="/">Find a company</ButtonLink>
      </div>
    );
  }
  return (
    <>
      <p className="mt-3 max-w-[70ch] text-lg">
        Kept in this browser only, up to {MAX_SAVED}. Scores describe one document each, so they aren&apos;t a ranking of companies.
      </p>
      <ul className="mt-8 border-t border-ink">
        {saved.map((r) => {
          const { data } = r;
          const score = formatScore(data.esg_integrity_score);
          return (
            <li key={r.id} className="grid grid-cols-[5.5rem_1fr] items-center gap-x-6 gap-y-1 border-b border-desk-deep py-5 sm:grid-cols-[5.5rem_1fr_auto]">
              <p className="nums row-span-2 text-3xl font-bold sm:row-span-1">
                {score ?? <span className="block text-base leading-tight text-unassessed">Not enough data</span>}
              </p>
              <div className="min-w-0">
                <Link href={companyHref(data.market, data.ticker, { doc: data.source?.document_id })} className={`${textLink} text-lg font-semibold`}>
                  {data.company_name}
                </Link>
                <p>
                  {data.source ? DOCUMENT_TYPE[data.source.source_type] : "Report"}, {data.reporting_period ?? "year not stated"}. {MARKETS[data.market].name}.
                </p>
                <p className="text-sm text-ink-soft">
                  {plural(data.claim_scores.length, "claim")}, assessed {formatDate(r.savedAt)}
                  {data.source?.origin === "user_submitted" ? ". Unverified link you supplied" : ""}
                </p>
                {fewClaims(data) !== null ? <p className="text-sm font-semibold text-unsub">Few claims, so treat this score with caution</p> : null}
              </div>
              <Button variant="quiet" className="justify-start px-0" onClick={() => remove(r.id)} aria-label={`Remove ${data.company_name}, ${data.reporting_period ?? "year not stated"}`}>
                Remove
              </Button>
            </li>
          );
        })}
      </ul>
      <div className="mt-6 flex flex-wrap items-center gap-3">
        {confirming ? (
          <>
            <span>Remove all {saved.length}? This can&apos;t be undone.</span>
            <Button
              variant="line"
              onClick={() => {
                clear();
                setConfirming(false);
              }}
            >
              Remove all
            </Button>
            <Button variant="quiet" onClick={() => setConfirming(false)}>
              Keep them
            </Button>
          </>
        ) : (
          <Button variant="quiet" className="px-0" onClick={() => setConfirming(true)}>
            Remove all
          </Button>
        )}
      </div>
    </>
  );
}

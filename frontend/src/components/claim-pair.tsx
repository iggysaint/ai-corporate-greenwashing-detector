import type { AssessmentCategory } from "@/lib/api/types";
import { highlightShared } from "@/lib/highlight";
import { cn } from "@/lib/utils";
import { SourceLink, Verdict } from "./ui";

export interface Passage {
  id: string;
  quote: string;
  note?: string;
  /** Opens the document at the page the passage came from */
  href?: string | null;
}

function Highlighted({ claim, quote }: { claim: string; quote: string }) {
  return highlightShared(claim, quote).map((s, i) => (s.shared ? <mark key={i} className="mark">{s.text}</mark> : s.text));
}

/** The product in one view: the company's claim on the left, what its report shows on the right. */
export function ClaimPair({
  claim,
  passages,
  verdict,
  large,
  source,
  children,
}: {
  claim: string;
  passages: Passage[];
  verdict: AssessmentCategory;
  large?: boolean;
  source?: { href: string; label: string };
  children?: React.ReactNode;
}) {
  return (
    <div className="grid border border-ink md:grid-cols-2">
      <div className="flex flex-col p-5 sm:p-6">
        <h3 className="text-sm font-semibold text-ink-soft">The company says</h3>
        <blockquote className={cn("doc mt-3", large ? "text-xl leading-snug" : "text-lg")}>{claim}</blockquote>
        {source ? (
          <p className="mt-2 text-sm">
            <SourceLink href={source.href}>{source.label}</SourceLink>
          </p>
        ) : null}
        <div className="mt-auto pt-5">
          <Verdict value={verdict} className="text-lg" />
          {children}
        </div>
      </div>
      <div className="border-t border-ink bg-desk p-5 sm:p-6 md:border-t-0 md:border-l">
        <h3 className="text-sm font-semibold text-ink-soft">The report shows</h3>
        {passages.length === 0 ? (
          <p className="mt-3">No other passage in the report relates closely enough to back this up. The claim stands alone.</p>
        ) : (
          <ul className="mt-3 space-y-5">
            {passages.map((p) => (
              <li key={p.id}>
                <blockquote className="doc whitespace-pre-line">
                  <Highlighted claim={claim} quote={p.quote} />
                </blockquote>
                {p.note ? (
                  <p className="mt-1 text-sm text-ink-soft">
                    {p.note} {p.href ? <SourceLink href={p.href}>Open the page</SourceLink> : null}
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

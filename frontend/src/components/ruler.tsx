import type { ClaimScoreDetail } from "@/lib/api/types";
import { formatScore, plural, VERDICT } from "@/lib/format";
import { cn } from "@/lib/utils";

/** Score bands from methodology 1.1.0. They don't overlap, so position alone tells you the verdict. */
const BANDS = [
  { from: 15, to: 35, label: "Not shown" },
  { from: 50, to: 70, label: "Partly backed" },
  { from: 80, to: 100, label: "Backed" },
];

const MAX_STACK = 76;

/** Pile claims with the same score on top of each other; a taller mark counts for more in the score. */
function stacks(claims: ClaimScoreDetail[]) {
  const bins = new Map<number, ClaimScoreDetail[]>();
  for (const c of claims) {
    const x = Math.round(c.claim_score / 2) * 2;
    bins.set(x, [...(bins.get(x) ?? []), c]);
  }
  const height = (c: ClaimScoreDetail) => 5 + c.effective_weight * 5;
  const tallest = Math.max(0, ...[...bins.values()].map((b) => b.reduce((s, c) => s + height(c) + 2, 0)));
  const scale = tallest > MAX_STACK ? MAX_STACK / tallest : 1;
  return [...bins].map(([x, list]) => ({
    x,
    marks: [...list]
      .sort((a, b) => b.effective_weight - a.effective_weight)
      .map((claim) => ({ claim, h: Math.max(2, height(claim) * scale) })),
  }));
}

export interface RulerRow {
  label: string;
  score: number | null;
  claims: ClaimScoreDetail[];
}

/** 0–100 ruler with every scored claim drawn as a mark, one row per pillar. */
export function Ruler({ rows, onSelect }: { rows: RulerRow[]; onSelect?: (claimId: string) => void }) {
  return (
    <div>
      <div className="divide-y divide-page border-y border-ink">
        {rows.map((row) => {
          const scored = row.claims.filter((c) => c.included_in_score);
          const score = formatScore(row.score);
          return (
            <div key={row.label} className="grid grid-cols-[1fr_auto] items-end sm:grid-cols-[8.5rem_1fr_7rem]">
              <p className="pt-3 font-semibold sm:self-center sm:py-3">{row.label}</p>
              <p className="pt-3 text-right sm:order-3 sm:self-center sm:py-3">
                {score !== null ? (
                  <>
                    <span className="nums text-xl font-bold">{score}</span>
                    <span className="text-sm text-ink-soft"> / 100</span>
                  </>
                ) : (
                  <span className="text-sm font-semibold text-unassessed">No score</span>
                )}
              </p>
              <div className="relative col-span-2 h-[92px] bg-desk/50 px-2 sm:col-span-1 sm:order-2">
                <div
                  className="relative h-full"
                  role="img"
                  aria-label={
                    score !== null
                      ? `${row.label}: ${score} out of 100 from ${plural(scored.length, "claim")}.`
                      : `${row.label}: no claims that could be scored.`
                  }
                >
                  {BANDS.map((b) => (
                    <div key={b.label} className="absolute inset-y-0 bg-desk-deep/70" style={{ left: `${b.from}%`, width: `${b.to - b.from}%` }} />
                  ))}
                  {score === null ? (
                    <div className="hatch absolute inset-0 grid place-items-center">
                      <span className="bg-page px-3 py-1 text-center text-sm">
                        Nothing here could be scored. That&apos;s missing data, not a zero.
                      </span>
                    </div>
                  ) : (
                    <div className="absolute inset-y-0 w-0.5 -translate-x-1/2 bg-ink" style={{ left: `${row.score}%` }}>
                      <div className="absolute top-0 left-1/2 size-2.5 -translate-x-1/2 bg-ink [clip-path:polygon(0_0,100%_0,50%_100%)]" />
                    </div>
                  )}
                  {stacks(scored).map((s) => (
                    <div key={s.x} className="absolute bottom-0 flex w-3 -translate-x-1/2 flex-col-reverse gap-0.5" style={{ left: `${s.x}%` }}>
                      {s.marks.map(({ claim, h }) => (
                        <button
                          key={claim.claim_id}
                          type="button"
                          tabIndex={-1}
                          disabled={!onSelect}
                          title={claim.claim_text}
                          onClick={() => onSelect?.(claim.claim_id)}
                          style={{ height: h }}
                          className={cn("block w-full ring-ink hover:enabled:ring-2", VERDICT[claim.assessment].fill)}
                        />
                      ))}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          );
        })}
      </div>
      <div aria-hidden className="relative h-11 text-sm text-ink-soft sm:mr-[7rem] sm:ml-[8.5rem]">
        <div className="absolute inset-x-2">
          <span className="absolute top-1.5 -left-2">
            0<span className="hidden md:inline"> Contradicted</span>
          </span>
          {BANDS.map((b) => (
            <span key={b.label} className="absolute top-1.5 -translate-x-1/2 text-center leading-tight sm:whitespace-nowrap" style={{ left: `${(b.from + b.to) / 2}%` }}>
              {b.label}
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}

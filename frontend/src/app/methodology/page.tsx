import type { Metadata } from "next";
import { Verdict } from "@/components/ui";
import type { AssessmentCategory } from "@/lib/api/types";
import { FEW_CLAIMS, VERDICT, VERDICTS } from "@/lib/format";

export const metadata: Metadata = { title: "How the score works" };

/*
 * Plain-language version of docs/ESG_INTEGRITY_SCORE_METHODOLOGY.md (methodology 1.7.0). Change both together.
 */

const BAND: Record<AssessmentCategory, [string, string]> = {
  supported: ["90", "80 to 100"],
  partially_supported: ["60", "50 to 70"],
  unsubstantiated: ["25", "15 to 35"],
  inconsistent: ["0", "Always 0"],
  insufficient_evidence: ["None", "Left out"],
};

const ADJUSTMENTS = [
  ["High confidence in the verdict", "+3"],
  ["Low confidence in the verdict", "−3"],
  ["Cited passages are closely related to the claim (average relevance 0.40 or more)", "+3"],
  ["Cited passages are loosely related (average relevance under 0.20)", "−3"],
  ["No passage cited", "−3"],
  ["Each limit or caveat noted", "−2, up to −6"],
];

const TYPES = [
  ["Achievement", "A result already delivered", "1.5"],
  ["Target", "A commitment for the future", "1.3"],
  ["Current state", "A figure or fact about today", "1.2"],
  ["Policy", "A standard, code or rule", "0.9"],
  ["General statement", "An aspiration or introduction", "0.6"],
];

const SECTORS = [
  ["Mining", "Water, pollution, waste, biodiversity, safety, community, galamsey, tailings, land rehabilitation, cyanide"],
  ["Oil and gas", "Emissions, climate, pollution, safety, community, oil spills, gas flaring"],
  ["Agriculture", "Biodiversity, water, supply chain, labour, cocoa, palm oil, deforestation, smallholders"],
  ["Banking", "Governance, ethics, compliance, risk, financial inclusion, mobile money, anti-money laundering, data protection"],
  ["Telecommunications", "Energy, emissions, waste, digital inclusion, e-waste, mobile money, data privacy"],
  ["Technology", "Energy, emissions, supply chain, recycling, e-waste, conflict minerals, data privacy"],
  ["Manufacturing", "Emissions, energy, waste, pollution, water, safety, labour, effluent"],
  ["Consumer goods", "Waste, recycling, water, supply chain, packaging, plastics"],
];

const CONTENTS = [
  ["measures", "What the score means"],
  ["claims", "Judging a claim"],
  ["weight", "How much a claim counts"],
  ["overall", "From claims to a score"],
  ["reliance", "How far to rely on it"],
  ["gaps", "When data is missing"],
  ["sectors", "Priority topics by sector"],
  ["limits", "Known limits"],
];

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="[&>p]:mt-3 [&>p]:max-w-[68ch]">
      <h2 id={id} className="text-2xl font-bold">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Table({ head, rows, caption }: { head: string[]; rows: React.ReactNode[][]; caption: string }) {
  return (
    <div className="mt-5 overflow-x-auto" tabIndex={0} role="region" aria-label={caption}>
      <table className="w-full text-left">
        <caption className="sr-only">{caption}</caption>
        <thead className="border-b border-ink align-bottom">
          <tr>
            {head.map((h) => (
              <th key={h} scope="col" className="py-2 pr-6 font-semibold">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-desk-deep align-top">
              {r.map((c, j) => (
                <td key={j} className={j === 0 ? "py-3 pr-6 font-semibold" : "py-3 pr-6"}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function MethodologyPage() {
  return (
    <div className="pt-10">
      <h1 className="text-3xl font-bold sm:text-4xl">How the score works</h1>
      <p className="mt-4 max-w-[62ch] text-lg">
        Substantia follows fixed, published rules. The same document always gives the same score, and every result shows the claims, passages and
        weights behind it. This page describes method version 1.7.0.
      </p>
      <div className="mt-12 grid gap-12 lg:grid-cols-[14rem_minmax(0,1fr)]">
        <nav aria-label="On this page">
          <ul className="lg:sticky lg:top-6">
            {CONTENTS.map(([id, label]) => (
              <li key={id}>
                <a href={`#${id}`} className="block border-b border-desk-deep py-2 hover:text-petrol hover:underline">
                  {label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
        <div className="min-w-0 space-y-14">
          <Section id="measures" title="What the score means">
            <p>
              The ESG Integrity Score runs from 0 to 100. It measures one thing: how well a company&apos;s sustainability claims are backed by evidence
              in the document they appear in. A high score means the claims that could be checked are consistently backed.
            </p>
            <p>
              It isn&apos;t a rating of how sustainable the company is. A heavy polluter that reports candidly can score higher than a small company
              with vague promises. It doesn&apos;t prove greenwashing, which depends on intent and outside facts. It isn&apos;t an audit or investment
              advice, and nobody has independently validated the weights.
            </p>
          </Section>

          <Section id="claims" title="Judging a claim">
            <p>
              A claim is never evidence for itself. Its own sentence, and near-copies of it elsewhere in the report, are set aside before the search
              begins. Saying something twice doesn&apos;t prove it, and the same fact told again in other words counts as one claim.
            </p>
            <p>
              &ldquo;We planted 4,500 trees, reinforcing our commitment to nature&rdquo; is judged as a result, not as a promise.
            </p>
            <p>
              A claim with a figure needs that figure confirmed in a sentence about the same thing. A claim without one needs a passage that adds
              a real amount, not another general promise. A policy needs a sign that it is used, such as training or reporting. Titles, contents
              lists, awards, directors&apos; biographies and the auditor&apos;s standard wording count as neither claims nor evidence.
            </p>
            <p>
              Disclaimers and forecasts about the world count as neither, even when they use the same words as a promise. &ldquo;The world is not
              yet on a path to net zero by 2050&rdquo; commits the company to nothing. Goals and rules set by governments, regulators and
              treaties aren&apos;t the company&apos;s claims.
            </p>
            <p>
              Notices the law requires are left out too, such as where a code of ethics is published or how changes to it are announced. They
              don&apos;t show how the company behaves.
            </p>
            <p>
              A dated target, such as net zero by 2040, counts as backed when the report confirms the same target elsewhere. That shows the target
              exists, not that it will be met.
            </p>
            <p>
              A claim is marked inconsistent when the report gives a clashing figure. This is checked for the share of women in the workforce or on
              the board, and for percentages on emissions, renewable energy, water and waste that are more than 20 points apart. The two figures
              may use different definitions, so read both passages.
            </p>
            <p>
              What remains is searched for related passages, and the claim gets one of five verdicts. A verdict sets a starting score and a
              range the claim can&apos;t leave, so a well-documented weak claim never outranks a properly backed one.
            </p>
            <Table
              caption="Verdicts and score ranges"
              head={["Verdict", "What it means", "Starts at", "Range"]}
              rows={VERDICTS.map((v) => [<Verdict key={v} value={v} className="whitespace-nowrap" />, VERDICT[v].meaning, BAND[v][0], <span key="r" className="whitespace-nowrap">{BAND[v][1]}</span>])}
            />
            <p>The quality of the evidence then moves the score up or down by at most 10 points, inside that range.</p>
            <Table caption="Evidence quality adjustments" head={["Evidence", "Points"]} rows={ADJUSTMENTS.map(([a, b]) => [<span key="a" className="font-normal">{a}</span>, <span key="b" className="nums whitespace-nowrap">{b}</span>])} />
          </Section>

          <Section id="weight" title="How much a claim counts">
            <p>Results count for more than intentions, and both count for more than general statements.</p>
            <Table caption="Weight by kind of claim" head={["Kind of claim", "Example of what it covers", "Weight"]} rows={TYPES} />
            <p>
              The weight is multiplied by 1.2 if the claim gives a figure or a deadline, and by 1.3 if it concerns a priority topic for the
              company&apos;s sector.
            </p>
            <p>
              Light claims (weight under 1.0) can make up at most a quarter of a pillar when heavier claims are present. Publishing pages of vague
              statements therefore can&apos;t bury a claim that failed.
            </p>
          </Section>

          <Section id="overall" title="From claims to a score">
            <p>
              Claims are grouped into three pillars. Each pillar&apos;s score is the weighted average of its claims. The overall score combines the
              pillars: Environmental 40%, Social 35%, Governance 25%.
            </p>
            <p>
              A pillar with only one or two claims that could be checked counts for a third or two thirds of its usual share. Pillars without a score
              are left out and the others make up the total.
            </p>
          </Section>

          <Section id="reliance" title="How far to rely on it">
            <p>Read three other figures beside the score.</p>
            <Table
              caption="Figures to read beside the score"
              head={["Figure", "What it tells you"]}
              rows={[
                ["Evidence found", "The share of claims for which a related passage turned up. It doesn't say the passage agreed with the claim."],
                ["At least partly backed", "The share of checked claims that were backed or partly backed, each counted once."],
                ["Confidence", "Medium needs at least 5 checked claims and evidence for half of them. Low means fewer. High isn't available, because claims are checked by fixed rules rather than a human reader."],
              ]}
            />
          </Section>

          <Section id="gaps" title="When data is missing">
            <p>
              An overall score needs at least 3 claims that can be checked, and related evidence for at least half of all the claims found.
              Otherwise you&apos;ll see &ldquo;Not enough data&rdquo;, because a number resting on a few claims would mislead. A pillar with
              nothing to check shows &ldquo;No score&rdquo;. Neither is ever shown as zero, because a gap in the data isn&apos;t a failing.
            </p>
            <p>
              A score that rests on fewer than {FEW_CLAIMS} claims comes with a warning, because a single claim can change it a lot. The warning
              doesn&apos;t change the score.
            </p>
          </Section>

          <Section id="sectors" title="Priority topics by sector">
            <p>The same rules apply in the United States and Ghana. Only the company&apos;s sector changes which topics count for more.</p>
            <Table caption="Priority topics by sector" head={["Sector", "Topics that count 1.3 times"]} rows={SECTORS} />
          </Section>

          <Section id="limits" title="Known limits">
            <ul className="mt-3 max-w-[68ch] list-disc space-y-2 pl-5">
              <li>Only one document is read at a time. Evidence in another report, the news or a database isn&apos;t seen.</li>
              <li>Fixed rules match words, figures and dates. They can miss context, especially in long tables, so read the passage yourself.</li>
              <li>A report can repeat a claim in new words. That can still be taken for evidence, especially for dated targets, so check that the passage adds facts.</li>
              <li>Claims the system fails to spot aren&apos;t counted anywhere.</li>
              <li>If you supply a link, Substantia can&apos;t confirm the document is genuine or belongs to that company.</li>
            </ul>
          </Section>
        </div>
      </div>
    </div>
  );
}

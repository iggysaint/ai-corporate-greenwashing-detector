"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ANALYSIS_TIMEOUT_MS, isApiError } from "@/lib/api/client";
import { api, type ReportSelection } from "@/lib/api/endpoints";
import type { AssessedSource, GseCompany, GseCompanyDetailResponse, MarketId, SecCompany } from "@/lib/api/types";
import { DOCUMENT_TYPE, formatDate, formatElapsed, formatScore, MARKETS, plural } from "@/lib/format";
import { useApiQuery, useNow } from "@/lib/hooks/use-api";
import { resultsFor, type SavedResult } from "@/lib/library";
import { companyHref, type CompanyView } from "@/lib/links";
import { cn } from "@/lib/utils";
import { isMarketId, validateTicker } from "@/lib/validation";
import { Claims } from "@/components/company/claims";
import { GseReports, SecReport } from "@/components/company/reports";
import { Score } from "@/components/company/score";
import { Button, ButtonLink, ErrorNote, Loading, SourceLink } from "@/components/ui";
import { runKey, useWorkspace } from "@/components/workspace";

export function CompanyPage() {
  const params = useSearchParams();
  const market = params.get("market");
  const checked = isMarketId(market) ? validateTicker(params.get("ticker") ?? "", market) : null;
  if (!isMarketId(market) || !checked?.ok) {
    return (
      <div className="py-16">
        <h1 className="text-3xl font-bold">Which company?</h1>
        <p className="mt-3 mb-6">{checked && !checked.ok ? checked.error : "This link doesn't name a company and market."}</p>
        <ButtonLink href="/">Find a company</ButtonLink>
      </div>
    );
  }
  return <Company key={`${market}:${checked.value}`} market={market} ticker={checked.value} />;
}

type Profile = { market: "us_sec"; company: SecCompany } | ({ market: "gh_gse" } & GseCompanyDetailResponse);

async function loadProfile(market: MarketId, ticker: string, signal: AbortSignal): Promise<Profile> {
  return market === "us_sec"
    ? { market, company: await api.secCompany(ticker, { signal }) }
    : { market, ...(await api.gseCompany(ticker, { signal })) };
}

function Company({ market, ticker }: { market: MarketId; ticker: string }) {
  const params = useSearchParams();
  const router = useRouter();
  const { ready, saved, runs, start, stop } = useWorkspace();
  const profile = useApiQuery(`profile:${market}:${ticker}`, (signal) => loadProfile(market, ticker, signal));
  const filing = useApiQuery(market === "us_sec" ? `filing:${ticker}` : null, (signal) => api.secLatestFiling(ticker, { signal }));

  const results = resultsFor(saved, market, ticker);
  const docParam = params.get("doc");
  const current = results.find((r) => r.data.source?.document_id === docParam) ?? results[0] ?? null;
  const missing = ready && docParam !== null && current?.data.source?.document_id !== docParam;
  const view: CompanyView = params.get("view") === "claims" ? "claims" : "score";
  const run = runs[runKey(market, ticker)] ?? null;
  const running = run?.status === "running";
  const [choosing, setChoosing] = useState(false);
  const [draft, setDraft] = useState<ReportSelection | null>(null);
  const tabs = useRef<HTMLDivElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);

  const doc = current?.data.source?.document_id ?? null;
  const name = profile.data?.company.company_name ?? current?.data.company_name ?? ticker;

  useEffect(() => {
    document.title = `${name} | Substantia`;
  }, [name]);

  function assessReport(report: ReportSelection) {
    start(market, ticker, report);
    setChoosing(false);
    // Drop ?doc= so the page shows the newest result when this run finishes
    router.replace(companyHref(market, ticker), { scroll: false });
    window.scrollTo({ top: 0 });
    heading.current?.focus({ preventScroll: true }); // the pressed button goes away
  }

  function stopRun() {
    stop(market, ticker);
    heading.current?.focus({ preventScroll: true });
  }

  function openClaim(id: string | null) {
    const href = companyHref(market, ticker, { doc, view: "claims", claim: id });
    const wide = window.matchMedia("(min-width: 1024px)").matches;
    // On a phone the claim replaces the list, so Back should return to the list
    if (wide && view === "claims") router.replace(href, { scroll: false });
    else router.push(href, { scroll: false });
    if (!wide || view !== "claims") tabs.current?.scrollIntoView();
    // Coming from the score, the pressed link goes away
    if (view !== "claims") tabs.current?.querySelector<HTMLElement>("#tab-claims")?.focus({ preventScroll: true });
  }

  const showPicker = !running && (!current || choosing);

  return (
    <div className="pt-10">
      <header className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4">
        <div className="min-w-0">
          <h1 ref={heading} tabIndex={-1} className="text-3xl leading-tight font-bold break-words outline-none sm:text-4xl">
            {name}
          </h1>
          <p className="mt-2 text-lg text-ink-soft">
            {ticker}, {MARKETS[market].exchange}
          </p>
        </div>
        {profile.data ? <Facts profile={profile.data} /> : null}
      </header>

      {profile.status === "error" ? (
        <div className="mt-8">
          <ErrorNote error={profile.error} onRetry={profile.reload} />
        </div>
      ) : null}
      {!ready || (profile.status === "loading" && !current) ? <Loading>Looking up {ticker}</Loading> : null}

      {running ? (
        <Progress startedAt={run.startedAt} onStop={stopRun} />
      ) : run?.status === "error" ? (
        <div className="mt-8">
          <ErrorNote error={run.error} onRetry={needsLink(run.error) ? undefined : () => assessReport(run.report)} />
        </div>
      ) : null}

      {missing ? (
        <p className="mt-8 border-l-4 border-petrol bg-desk px-5 py-4">
          The result this link points to isn&apos;t saved in this browser. {current ? "Showing your latest result for this company instead." : "Assess the report to see it here."}
        </p>
      ) : null}

      {current ? (
        <ReportBar
          current={current}
          others={results.filter((r) => r !== current)}
          onSwitch={(r) => router.push(companyHref(market, ticker, { doc: r.data.source?.document_id, view }), { scroll: false })}
          choosing={choosing}
          onToggle={() => setChoosing((c) => !c)}
          disabled={running}
        />
      ) : null}

      {showPicker && ready && profile.data ? (
        <section className="mt-10 max-w-[860px]" aria-labelledby="pick">
          <h2 id="pick" className="mb-3 text-xl font-bold">
            Choose a report to read
          </h2>
          {profile.data.market === "gh_gse" ? (
            <GseReports
              documents={profile.data.documents}
              saved={results}
              busy={running}
              draft={draft}
              onAssess={assessReport}
              onAssessLink={(report) => {
                setDraft(report);
                assessReport(report);
              }}
            />
          ) : filing.status === "success" ? (
            <SecReport filing={filing.data.filing} saved={results} busy={running} onAssess={assessReport} />
          ) : filing.status === "error" ? (
            <ErrorNote error={filing.error} onRetry={filing.reload} />
          ) : (
            <Loading>Finding the latest annual filing</Loading>
          )}
          {!current ? <Expect /> : null}
        </section>
      ) : null}

      {current ? (
        <>
          <div ref={tabs} className="mt-10 mb-10 flex scroll-mt-4 gap-6 border-b border-ink" role="tablist" aria-label="Result">
            {(["score", "claims"] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="tab"
                id={`tab-${v}`}
                aria-selected={view === v}
                aria-controls="result"
                onClick={() => router.replace(companyHref(market, ticker, { doc, view: v }), { scroll: false })}
                className={cn(
                  "-mb-px border-b-4 px-1 py-3 text-lg",
                  view === v ? "border-ink font-bold" : "border-transparent text-ink-soft hover:text-ink",
                )}
              >
                {v === "score" ? "Score" : `Claims and evidence (${current.data.claim_scores.length})`}
              </button>
            ))}
          </div>
          <div id="result" role="tabpanel" aria-labelledby={`tab-${view}`} key={current.id}>
            {view === "claims" ? (
              <Claims data={current.data} selectedId={params.get("claim")} onSelect={openClaim} />
            ) : (
              <Score data={current.data} onSelectClaim={openClaim} />
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}

const needsLink = (error: unknown) =>
  isApiError(error) &&
  ["gse_document_source_required", "ssrf_security_violation", "security_validation_error"].includes(error.code ?? "");

function Facts({ profile }: { profile: Profile }) {
  const facts: [string, React.ReactNode][] = [];
  if (profile.market === "us_sec") {
    const c = profile.company;
    if (c.sic_description) facts.push(["Industry", c.sic_description]);
    if (c.exchange) facts.push(["Listed on", c.exchange]);
  } else {
    const c: GseCompany = profile.company;
    if (c.sector) facts.push(["Sector", c.sector]);
    if (c.website) {
      const url = /^https?:\/\//i.test(c.website) ? c.website : `https://${c.website}`;
      facts.push(["Website", <SourceLink key="w" href={url}>{c.website.replace(/^https?:\/\//i, "").replace(/\/$/, "")}</SourceLink>]);
    }
  }
  return (
    <dl className="flex flex-wrap gap-x-10 gap-y-2">
      {facts.map(([k, v]) => (
        <div key={k}>
          <dt className="text-sm text-ink-soft">{k}</dt>
          <dd className="font-semibold">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

const ORIGIN: Record<AssessedSource["origin"], string> = {
  sec_edgar: "Official filing from SEC EDGAR",
  verified_catalog: "From our list of checked reports",
  user_submitted: "Link you supplied. Substantia hasn't checked that it's this company's report",
};

function ReportBar({
  current,
  others,
  onSwitch,
  choosing,
  onToggle,
  disabled,
}: {
  current: SavedResult;
  others: SavedResult[];
  onSwitch: (r: SavedResult) => void;
  choosing: boolean;
  onToggle: () => void;
  disabled: boolean;
}) {
  const s = current.data.source;
  const date = formatDate(s?.published);
  return (
    <section aria-label="Report" className="mt-8 bg-desk px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-x-8 gap-y-3">
        <div className="min-w-0">
          <p className="text-lg font-semibold break-words">{s?.title ?? "Report"}</p>
          <p className="text-ink-soft">
            {s ? `${DOCUMENT_TYPE[s.source_type]}, ${s.reporting_period ?? "year not stated"}${date ? `, dated ${date}` : ""}. ` : ""}
            <SourceLink href={s?.url}>Open the document</SourceLink>
          </p>
          <p className={cn("text-sm", s?.origin === "user_submitted" ? "font-semibold text-unsub" : "text-ink-soft")}>
            {s ? `${ORIGIN[s.origin]}.` : ""} Assessed {formatDate(current.savedAt)}.
          </p>
          {s?.scanned ? (
            <p className="mt-1 max-w-[65ch] text-sm font-semibold">
              This report is a scan, so its text was read from pictures of the pages. Words and figures can be misread: check a quote
              against the document before relying on it.
            </p>
          ) : null}
        </div>
        <Button variant="line" className="no-print" aria-expanded={choosing} disabled={disabled} onClick={onToggle}>
          {choosing ? "Keep this report" : "Choose another report"}
        </Button>
      </div>
      {others.length > 0 ? (
        <div className="no-print mt-3 flex flex-wrap items-center gap-x-4 border-t border-rule pt-2">
          <span className="text-sm text-ink-soft">Also assessed</span>
          {others.map((r) => (
            <Button key={r.id} variant="quiet" className="px-0" onClick={() => onSwitch(r)}>
              {r.data.source?.reporting_period ?? r.data.source?.title} ({formatScore(r.data.esg_integrity_score) ?? "no score"})
            </Button>
          ))}
        </div>
      ) : null}
    </section>
  );
}

function Progress({ startedAt, onStop }: { startedAt: number; onStop: () => void }) {
  const now = useNow(true);
  return (
    <section className="mt-8 bg-desk" aria-label="Assessment in progress">
      <div className="h-1.5 overflow-hidden bg-desk-deep">
        <div className="sweep h-full w-1/4 bg-petrol" />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-6 px-5 py-6">
        <div className="max-w-[62ch]">
          <p role="status" className="text-xl font-bold">
            Reading the report
          </p>
          <p className="mt-1">
            Downloading the document, finding its sustainability claims, and looking for evidence of each one. Long reports can take several
            minutes. You can use the rest of the site while you wait.
          </p>
        </div>
        <div className="flex items-center gap-5">
          <span className="nums text-2xl font-bold" aria-label="Time elapsed">
            {formatElapsed(now - startedAt)}
          </span>
          <Button variant="line" onClick={onStop} title={`Stops by itself after ${plural(Math.round(ANALYSIS_TIMEOUT_MS / 60000), "minute")}`}>
            Stop
          </Button>
        </div>
      </div>
    </section>
  );
}

function Expect() {
  return (
    <div className="mt-8 max-w-[65ch] text-ink-soft">
      <p>
        Substantia reads one document at a time. It picks out the sustainability claims, looks for evidence in that same document, and shows you
        both. Evidence published elsewhere isn&apos;t considered.
      </p>
    </div>
  );
}

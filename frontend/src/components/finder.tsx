"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useMemo, useState } from "react";
import { api } from "@/lib/api/endpoints";
import type { MarketId } from "@/lib/api/types";
import { MARKETS } from "@/lib/format";
import { useApiQuery } from "@/lib/hooks/use-api";
import { companyHref } from "@/lib/links";
import { cn } from "@/lib/utils";
import { validateTicker } from "@/lib/validation";
import { Button, ErrorNote, Field, Loading, textLink } from "./ui";

/** Choose a market, then type a US ticker or pick from the Ghana Stock Exchange list. */
export function Finder() {
  const router = useRouter();
  const name = useId();
  const [market, setMarket] = useState<MarketId>("gh_gse");
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const ghana = market === "gh_gse";
  const list = useApiQuery(ghana ? "gse-companies" : null, (signal) => api.gseCompanies({ signal }));

  // `?? []` because the site and the API deploy separately, so the API can briefly be a version behind
  const ready = useMemo(() => new Set(list.data?.with_reports ?? []), [list.data]);
  const matches = useMemo(() => {
    const needle = text.trim().toLowerCase();
    return [...(list.data?.companies ?? [])]
      .filter((c) => !needle || c.ticker.toLowerCase().includes(needle) || c.company_name.toLowerCase().includes(needle))
      .sort((a, b) => Number(ready.has(b.ticker)) - Number(ready.has(a.ticker)) || a.company_name.localeCompare(b.company_name));
  }, [list.data, text, ready]);

  function open() {
    const typed = text.trim().toLowerCase();
    const exact = matches.find((c) => c.ticker.toLowerCase() === typed || c.company_name.toLowerCase() === typed);
    if (ghana && typed && !exact && matches.length > 1) {
      setError(`${matches.length} companies match. Pick one from the list.`);
      return;
    }
    const result = validateTicker(ghana ? (exact ?? matches[0])?.ticker ?? text : text, market);
    if (result.ok) router.push(companyHref(market, result.value));
    else setError(result.error);
  }

  return (
    <form
      noValidate
      className="mt-8"
      onSubmit={(e) => {
        e.preventDefault();
        open();
      }}
    >
      <fieldset>
        <legend className="mb-1 font-semibold">Market</legend>
        <div className="flex">
          {(["gh_gse", "us_sec"] as const).map((m) => (
            <label
              key={m}
              className={cn(
                "flex min-h-11 flex-1 cursor-pointer items-center justify-center border border-ink-soft px-3 first:rounded-l-[5px] last:rounded-r-[5px] last:border-l-0 has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-petrol",
                market === m ? "bg-ink font-semibold text-white" : "hover:bg-desk",
              )}
            >
              <input
                type="radio"
                name={name}
                className="sr-only"
                checked={market === m}
                onChange={() => {
                  setMarket(m);
                  setError(null);
                }}
              />
              {MARKETS[m].name}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="mt-4 flex items-start gap-2">
        <Field
          key={market}
          className="min-w-0 flex-1"
          label={ghana ? "Company name or ticker" : "Ticker symbol"}
          hint={ghana ? undefined : "The exact symbol, such as AAPL or BRK-B. Names can't be searched for US companies."}
          error={error}
          value={text}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => {
            setText(e.target.value);
            setError(null);
          }}
        />
        <Button type="submit" className="mt-7">
          Open
        </Button>
      </div>

      {ghana ? (
        <div className="mt-3" aria-live="polite">
          {list.status === "error" ? (
            <ErrorNote error={list.error} onRetry={list.reload}>
              <p className="mt-1">You can still type an exact ticker, such as MTNGH.</p>
            </ErrorNote>
          ) : list.status !== "success" ? (
            <Loading>Loading companies on the Ghana Stock Exchange</Loading>
          ) : matches.length === 0 ? (
            <p className="py-3">No listed company matches &ldquo;{text}&rdquo;.</p>
          ) : (
            <ul className="max-h-[19rem] overflow-y-auto border-y border-ink">
              {matches.map((c) => (
                <li key={c.ticker} className="border-b border-desk-deep last:border-0">
                  <Link href={companyHref("gh_gse", c.ticker)} className="flex justify-between gap-4 px-2 py-2.5 hover:bg-desk focus-visible:-outline-offset-2">
                    <span>
                      <span className="block font-semibold">{c.company_name}</span>
                      {ready.size > 0 && !ready.has(c.ticker) ? <span className="block text-sm text-ink-soft">No report on file, needs a link</span> : null}
                    </span>
                    {c.company_name !== c.ticker ? <span className="text-ink-soft">{c.ticker}</span> : null}
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {ready.size > 0 ? (
            <p className="mt-2 text-sm text-ink-soft">
              {ready.size} of {list.data?.companies.length} companies have a report ready to assess. They&apos;re listed first.
            </p>
          ) : null}
          {list.data?.saved_list ? (
            <p className="mt-2 text-sm text-ink-soft">The live company list isn&apos;t available, so this is a saved list. It may miss recent listings.</p>
          ) : null}
        </div>
      ) : (
        <p className="mt-4">
          Try{" "}
          {["AAPL", "MSFT", "GOOGL"].map((t, i) => (
            <span key={t}>
              {i === 1 ? ", " : i === 2 ? " or " : ""}
              <Link href={companyHref("us_sec", t)} className={textLink}>
                {t}
              </Link>
            </span>
          ))}
          .
        </p>
      )}
    </form>
  );
}

"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api/endpoints";
import { companyHref } from "@/lib/links";
import { isMarketId } from "@/lib/validation";
import { cn } from "@/lib/utils";
import { useWorkspace } from "./workspace";

const NAV = [
  { href: "/", label: "Find a company" },
  { href: "/saved", label: "Saved" },
  { href: "/methodology", label: "Method" },
];

export function Wordmark() {
  return (
    <span className="inline-flex items-center gap-2.5 text-xl font-bold tracking-tight">
      <svg viewBox="0 0 30 20" aria-hidden className="h-5 w-[30px]">
        <path d="M0 3h12M0 10h12M0 17h12" stroke="currentColor" strokeWidth="3" />
        <rect x="15" y="4.5" width="15" height="11" fill="var(--color-marker)" />
        <path d="M17.5 10h10" stroke="var(--color-ink)" strokeWidth="3" />
      </svg>
      Substantia
    </span>
  );
}

/** Speaks up only when there is something to say: the server is waking up or can't be reached. */
function ServerNotice() {
  const [state, setState] = useState<"ok" | "waking" | "down">("ok");
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const slow = setTimeout(() => setState("waking"), 3000);
    api
      .health({ signal: controller.signal })
      .then(() => setState("ok"), () => !controller.signal.aborted && setState("down"))
      .finally(() => clearTimeout(slow));
    return () => {
      controller.abort();
      clearTimeout(slow);
    };
  }, [attempt]);
  if (state === "ok") return null;
  return (
    <div role="status" className="no-print bg-ink px-4 py-2 text-center text-sm text-white">
      {state === "waking" ? (
        "The analysis server is waking up. This can take about a minute."
      ) : (
        <>
          The analysis server can&apos;t be reached. Saved results still work.{" "}
          <button type="button" className="font-semibold underline underline-offset-4" onClick={() => setAttempt((n) => n + 1)}>
            Try again
          </button>
        </>
      )}
    </div>
  );
}

function RunningNotice() {
  const { runs } = useWorkspace();
  const running = Object.entries(runs).filter(([, r]) => r.status === "running");
  if (running.length === 0) return null;
  const [market, ticker] = running[0][0].split(":");
  return (
    <Link
      href={isMarketId(market) ? companyHref(market, ticker) : "/"}
      className="hidden text-sm font-semibold underline decoration-marker decoration-2 underline-offset-4 md:inline"
    >
      Reading {ticker}
      {running.length > 1 ? ` and ${running.length - 1} more` : ""}
    </Link>
  );
}

export function Header() {
  const pathname = usePathname();
  return (
    <>
      <a href="#main" className="sr-only z-20 bg-page px-4 py-2 focus:not-sr-only focus:fixed">
        Skip to content
      </a>
      <ServerNotice />
      <header className="no-print bg-petrol-deep text-white">
        <div className="mx-auto flex max-w-[1240px] flex-wrap items-center gap-x-8 px-4 sm:px-8">
          <Link href="/" className="py-4 outline-white focus-visible:outline-white">
            <Wordmark />
          </Link>
          <nav aria-label="Main" className="-mx-2 flex sm:ml-auto">
            {NAV.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                aria-current={pathname === n.href ? "page" : undefined}
                className={cn(
                  "border-b-4 border-transparent px-2 py-3 focus-visible:outline-white sm:px-3 sm:py-4",
                  pathname === n.href ? "border-white font-semibold" : "text-white/85 hover:text-white",
                )}
              >
                {n.label}
              </Link>
            ))}
          </nav>
          <RunningNotice />
        </div>
      </header>
    </>
  );
}

export function Footer() {
  return (
    <footer className="mt-24 bg-desk">
      <div className="mx-auto max-w-[1240px] px-4 py-8 text-sm text-ink-soft sm:px-8">
        <p className="max-w-[75ch]">
          Substantia checks how well a company&apos;s published claims are backed by the same published document. It
          doesn&apos;t rate overall ESG performance, prove greenwashing, or replace an audit, and it isn&apos;t investment
          advice. Results are saved only in your browser.
        </p>
      </div>
    </footer>
  );
}

"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { isApiError } from "@/lib/api/client";
import { assess, type ReportSelection } from "@/lib/api/endpoints";
import type { MarketId } from "@/lib/api/types";
import { addResult, LIBRARY_KEY, readLibrary, type SavedResult, writeLibrary } from "@/lib/library";

/**
 * An assessment in progress or failed. Runs live here, above the pages, because Next.js hides pages the user
 * leaves and runs their effect clean-ups; a run owned by a page would be cancelled by navigating away.
 */
export type Run = { report: ReportSelection } & (
  | { status: "running"; startedAt: number }
  | { status: "error"; error: unknown }
);

interface Workspace {
  ready: boolean;
  saved: SavedResult[];
  remove: (id: string) => void;
  clear: () => void;
  runs: Record<string, Run>;
  start: (market: MarketId, ticker: string, report?: ReportSelection) => void;
  stop: (market: MarketId, ticker: string) => void;
}

const Context = createContext<Workspace | null>(null);

export const runKey = (market: MarketId, ticker: string) => `${market}:${ticker}`;

export function WorkspaceProvider({ children }: { children: React.ReactNode }) {
  const [saved, setSaved] = useState<SavedResult[]>([]);
  const [ready, setReady] = useState(false);
  const [runs, setRuns] = useState<Record<string, Run>>({});
  const controllers = useRef(new Map<string, AbortController>());

  useEffect(() => {
    /* eslint-disable react-hooks/set-state-in-effect -- browser storage can only be read after mount */
    setSaved(readLibrary());
    setReady(true);
    /* eslint-enable react-hooks/set-state-in-effect */
    const onStorage = (e: StorageEvent) => {
      if (e.key === LIBRARY_KEY || e.key === null) setSaved(readLibrary());
    };
    window.addEventListener("storage", onStorage);
    return () => window.removeEventListener("storage", onStorage);
  }, []);

  /** Re-read before writing, so two open tabs don't erase each other's results. */
  const update = useCallback((change: (list: SavedResult[]) => SavedResult[]) => {
    const next = change(readLibrary());
    writeLibrary(next);
    setSaved(next);
  }, []);

  const start = useCallback(
    (market: MarketId, ticker: string, report: ReportSelection = {}) => {
      const key = runKey(market, ticker);
      if (controllers.current.has(key)) return;
      const controller = new AbortController();
      controllers.current.set(key, controller);
      setRuns((r) => ({ ...r, [key]: { status: "running", startedAt: Date.now(), report } }));

      const settle = (failure: Run | null) => {
        controllers.current.delete(key);
        setRuns((r) => {
          const next = { ...r };
          if (failure) next[key] = failure;
          else delete next[key];
          return next;
        });
      };
      assess(market, ticker, report, { signal: controller.signal }).then(
        (data) => {
          update((list) => addResult(list, data, new Date().toISOString()));
          settle(null);
        },
        (error: unknown) =>
          settle(isApiError(error) && error.kind === "aborted" ? null : { status: "error", error, report }),
      );
    },
    [update],
  );

  const stop = useCallback((market: MarketId, ticker: string) => {
    controllers.current.get(runKey(market, ticker))?.abort();
  }, []);
  const remove = useCallback((id: string) => update((list) => list.filter((r) => r.id !== id)), [update]);
  const clear = useCallback(() => update(() => []), [update]);

  const value = useMemo(
    () => ({ ready, saved, remove, clear, runs, start, stop }),
    [ready, saved, remove, clear, runs, start, stop],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useWorkspace(): Workspace {
  const ctx = useContext(Context);
  if (!ctx) throw new Error("useWorkspace must be used within WorkspaceProvider");
  return ctx;
}

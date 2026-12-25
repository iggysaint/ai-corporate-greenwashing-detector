import { describe, expect, it } from "vitest";
import type { EsgScoreBreakdown } from "./api/types";
import { highlightShared } from "./highlight";
import { addResult, MAX_SAVED, parseLibrary, resultsFor, type SavedResult } from "./library";

const result = (ticker: string, doc: string, market: "us_sec" | "gh_gse" = "gh_gse") =>
  ({ market, ticker, claim_scores: [], source: { document_id: doc } }) as unknown as EsgScoreBreakdown;

describe("saved results", () => {
  it("keeps different reports for one company apart and replaces a repeat", () => {
    let list: SavedResult[] = [];
    list = addResult(list, result("MTNGH", "a"), "2026-01-01");
    list = addResult(list, result("MTNGH", "b"), "2026-01-02");
    list = addResult(list, result("MTNGH", "a"), "2026-01-03");
    expect(list.map((r) => [r.data.source?.document_id, r.savedAt])).toEqual([
      ["a", "2026-01-03"],
      ["b", "2026-01-02"],
    ]);
  });

  it("knows a document by its address when its label, and so its id, has changed", () => {
    const at = (doc: string, url: string) => ({ ...result("TLW", doc), source: { document_id: doc, url } }) as unknown as EsgScoreBreakdown;
    let list = addResult([], at("old", "https://x.com/a.pdf"), "1");
    list = addResult(list, at("other", "https://x.com/b.pdf"), "2");
    list = addResult(list, at("new", "https://x.com/a.pdf"), "3");
    expect(list.map((r) => r.data.source?.document_id)).toEqual(["new", "other"]);
  });

  it("does not mix markets that share a ticker", () => {
    const list = addResult(addResult([], result("GCB", "a"), "x"), result("GCB", "b", "us_sec"), "y");
    expect(resultsFor(list, "gh_gse", "GCB")).toHaveLength(1);
  });

  it("is bounded", () => {
    let list: SavedResult[] = [];
    for (let i = 0; i < MAX_SAVED + 5; i++) list = addResult(list, result("T", String(i)), "x");
    expect(list).toHaveLength(MAX_SAVED);
    expect(list[0].data.source?.document_id).toBe(String(MAX_SAVED + 4));
  });

  it("survives damaged storage", () => {
    expect(parseLibrary(null)).toEqual([]);
    expect(parseLibrary("{not json")).toEqual([]);
    expect(parseLibrary('{"a":1}')).toEqual([]);
    expect(parseLibrary('[null, {"id":"x"}, {"id":"x","savedAt":"y","data":{"market":"nope"}}]')).toEqual([]);
  });
});

describe("highlightShared", () => {
  const shared = (claim: string, passage: string) =>
    highlightShared(claim, passage)
      .filter((s) => s.shared)
      .map((s) => s.text);

  it("marks figures and meaningful words, ignoring simple endings", () => {
    expect(shared("We reduced emissions by 15.8%", "Emission levels were reduced 15.8% overall")).toEqual(["Emission", "reduced", "15.8%"]);
  });

  it("ignores common words and different figures", () => {
    expect(shared("We have cut 30% this year", "They have 13% more this year")).toEqual([]);
  });

  it("never changes the quoted text", () => {
    const quote = "<b>Energy</b> use,\n fell 5% — “verified”.";
    expect(highlightShared("Energy fell 5%", quote).map((s) => s.text).join("")).toBe(quote);
  });
});

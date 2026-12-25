import { describe, expect, it } from "vitest";
import type { AssessmentCategory, EsgScoreBreakdown } from "./api/types";
import { fewClaims } from "./format";

const claims = (n: number, assessment: AssessmentCategory = "supported", category_group = "social") =>
  Array.from({ length: n }, () => ({ assessment, category_group }));
const result = (score: number | null, claim_scores: object[]) => ({ esg_integrity_score: score, claim_scores }) as unknown as EsgScoreBreakdown;

describe("fewClaims", () => {
  it("gives the number of claims behind a score that rests on fewer than 10", () => {
    expect(fewClaims(result(24, claims(3)))).toBe(3);
    expect(fewClaims(result(33, claims(9)))).toBe(9);
  });

  it("is null once a score rests on 10 claims", () => {
    expect(fewClaims(result(36, claims(10)))).toBeNull();
  });

  it("doesn't count claims that are left out of the score", () => {
    const data = result(36, [...claims(8), ...claims(5, "insufficient_evidence"), ...claims(4, "supported", "general")]);
    expect(fewClaims(data)).toBe(8);
  });

  it("is null when there is no score to be careful with", () => {
    expect(fewClaims(result(null, claims(2)))).toBeNull();
  });
});

import { describe, expect, it } from "vitest";
import { formatDate, formatPercent, formatScore, formatSigned } from "./format";
import { safeExternalUrl, validateReportingPeriod, validateReportUrl, validateTicker } from "./validation";

describe("validateTicker", () => {
  it("normalises and accepts SEC tickers including class shares", () => {
    expect(validateTicker(" aapl ", "us_sec")).toEqual({ ok: true, value: "AAPL" });
    expect(validateTicker("brk-b", "us_sec")).toEqual({ ok: true, value: "BRK-B" });
    expect(validateTicker("BRK.B", "us_sec")).toEqual({ ok: true, value: "BRK.B" });
  });
  it("rejects invalid input per market rules", () => {
    expect(validateTicker("", "us_sec").ok).toBe(false);
    expect(validateTicker("@@@", "us_sec").ok).toBe(false);
    expect(validateTicker("TOOLONGTICKER", "us_sec").ok).toBe(false);
    expect(validateTicker("BRK-B", "gh_gse").ok).toBe(false);
    expect(validateTicker("mtngh", "gh_gse")).toEqual({ ok: true, value: "MTNGH" });
  });
});

describe("validateReportUrl", () => {
  it("accepts public http(s) URLs", () => {
    expect(validateReportUrl("https://mtn.com.gh/report.pdf").ok).toBe(true);
  });
  it("rejects non-http schemes, credentials and bare hosts", () => {
    expect(validateReportUrl("javascript:alert(1)").ok).toBe(false);
    expect(validateReportUrl("file:///etc/passwd").ok).toBe(false);
    expect(validateReportUrl("https://user:pw@example.com/a.pdf").ok).toBe(false);
    expect(validateReportUrl("http://localhost/a.pdf").ok).toBe(false);
    expect(validateReportUrl("not a url").ok).toBe(false);
  });
  it("measures the encoded address, not what was typed", () => {
    expect(validateReportUrl(`https://example.com/${"a".repeat(2000)}`).ok).toBe(true);
    expect(validateReportUrl(`https://example.com/${"é".repeat(1000)}`).ok).toBe(false);
    expect(validateReportUrl("https://example.com/annual report.pdf")).toEqual({ ok: true, value: "https://example.com/annual%20report.pdf" });
  });
});

describe("validateReportingPeriod", () => {
  it("allows empty and short labels only", () => {
    expect(validateReportingPeriod("")).toEqual({ ok: true, value: "" });
    expect(validateReportingPeriod("FY2024").ok).toBe(true);
    expect(validateReportingPeriod("<script>").ok).toBe(false);
  });
  it("wants a real year, however it is spaced", () => {
    expect(validateReportingPeriod(" fy 2024 ")).toEqual({ ok: true, value: "FY2024" });
    expect(validateReportingPeriod("2023 / 24")).toEqual({ ok: true, value: "2023/24" });
    expect(validateReportingPeriod("2023-2024").ok).toBe(true);
    expect(validateReportingPeriod("1999/00").ok).toBe(true);
    for (const bad of ["123 456 789 012 345 678", "9999", "1", "report", "2020-2024", "1850"]) {
      expect(validateReportingPeriod(bad).ok, bad).toBe(false);
    }
  });
});

describe("safeExternalUrl", () => {
  it("only returns http(s) links", () => {
    expect(safeExternalUrl("https://www.sec.gov/x.htm")).toBe("https://www.sec.gov/x.htm");
    expect(safeExternalUrl("javascript:alert(1)")).toBeNull();
    expect(safeExternalUrl("SEC EDGAR Form 10-K, accession 000")).toBeNull();
    expect(safeExternalUrl(null)).toBeNull();
  });
});

describe("formatting of missing values", () => {
  it("never turns null into zero", () => {
    expect(formatScore(null)).toBeNull();
    expect(formatPercent(null)).toBeNull();
    expect(formatScore(0)).toBe("0");
    expect(formatPercent(73)).toBe("73%");
  });
  it("formats signed adjustments", () => {
    expect(formatSigned(3)).toBe("+3");
    expect(formatSigned(-6)).toBe("−6");
    expect(formatSigned(0)).toBe("0");
  });
});

describe("formatDate", () => {
  it("never dresses up unknown text as a date", () => {
    expect(formatDate("2025-03-01")).toBe("1 March 2025");
    expect(formatDate("unknown")).toBeNull();
    expect(formatDate("2024")).toBeNull();
    expect(formatDate(null)).toBeNull();
  });
});

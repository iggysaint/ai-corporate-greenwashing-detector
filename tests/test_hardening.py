"""Regression tests for document identity, download safety and public API protection."""

import asyncio
from unittest.mock import MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import httpx
import pytest
from starlette.middleware.cors import CORSMiddleware

from app.main import app
from app.models.market import MarketIdentifier, SourceOrigin
from app.services import gse_service as gse_module
from app.services.gse_service import KNOWN_PUBLIC_REPORTS, GSEDocumentSourceRequiredError, GSEService
from app.services.scoring_service import ScoringService
from app.utils import security
from app.utils.cache import BoundedCache
from app.utils.config import Settings
from app.utils.exceptions import SecurityValidationError, SSRFSecurityError
from app.utils.http_security import RateLimitMiddleware, SecurityHeadersMiddleware, is_heavy

PUBLIC_IP = "93.184.216.34"

REPORT_A = (
    "<p>We reduced carbon emissions by 11% relative to our 2021 baseline through solar power at our sites.</p>"
    "<p>We achieved 40% female representation on our Board of Directors in 2024.</p>"
)
REPORT_B = (
    "<p>We reduced water consumption by 77% relative to our 2019 baseline through recycling at our plants.</p>"
    "<p>We achieved 90% female representation on our Board of Directors in 2024.</p>"
)


@pytest.fixture(autouse=True)
def plain_text_pdfs(monkeypatch):
    """Catalogue links end in .pdf: stand in for the PDF reader so their text can be written inline."""
    monkeypatch.setattr(gse_module, "extract_text_from_pdf", lambda data: (data[8:].decode(), 1))


def _fetch(pages, url):
    text = pages[url].encode()
    return (b"%PDF-1.7" + text, "application/pdf") if url.endswith(".pdf") else (text, "text/html")


def _gse(pages):
    listing = MagicMock(status_code=200)
    listing.json.return_value = [{"name": "MTNGH", "price": 1}, {"name": "GCB", "price": 1}]
    http = MagicMock(spec=httpx.Client)
    http.get.return_value = listing
    return GSEService(http_client=http, document_fetcher=lambda url: _fetch(pages, url))


# ── Document identity ──────────────────────────────────────

URL_A, URL_B = "https://example.com/a.html", "https://example.com/b.html"


@pytest.mark.parametrize("first,second", [(URL_A, URL_B), (URL_B, URL_A)])
@pytest.mark.parametrize("period", ["2024", None])
def test_different_urls_never_share_a_document(first, second, period):
    """Two reports with the same issuer, type and period must each be judged on their own text."""
    svc = _gse({URL_A: REPORT_A, URL_B: REPORT_B})
    marker = {URL_A: "11%", URL_B: "77%"}
    results = {u: svc.analyze_company_document("GCB", source_url=u, reporting_period=period) for u in (first, second)}

    assert results[URL_A].document.document_id != results[URL_B].document.document_id
    for url, other in ((URL_A, URL_B), (URL_B, URL_A)):
        assert results[url].document.source_url == url
        blob = " ".join(
            e.claim_text + " ".join(r.quote for r in e.referenced_evidence) for e in results[url].evaluations
        )
        assert marker[url] in blob
        assert marker[other] not in blob


def test_catalogue_decides_identity_of_a_verified_report():
    """A wrong period typed next to a catalogued URL cannot relabel the report."""
    entry = KNOWN_PUBLIC_REPORTS["MTNGH"][1]
    svc = _gse({entry["source_url"]: REPORT_A})
    doc = svc.retrieve_document_from_url("MTNGH", entry["source_url"], reporting_period="1999")
    assert doc.reporting_period == entry["reporting_period"]
    assert doc.title == entry["title"]
    assert doc.source_origin == SourceOrigin.VERIFIED_CATALOG


def test_period_alone_selects_that_report_or_asks_for_one():
    entry = next(e for e in KNOWN_PUBLIC_REPORTS["MTNGH"] if e["reporting_period"] == "2022")
    svc = _gse({entry["source_url"]: REPORT_A})
    assert svc.analyze_company_document("MTNGH", reporting_period="2022").document.source_url == entry["source_url"]
    with pytest.raises(GSEDocumentSourceRequiredError):
        svc.analyze_company_document("MTNGH", reporting_period="1999")


def test_user_submitted_result_is_not_shared_with_other_users():
    entry = KNOWN_PUBLIC_REPORTS["MTNGH"][0]
    scoring = ScoringService(gse_service=_gse({URL_B: REPORT_B, entry["source_url"]: REPORT_A}))
    mine = scoring.calculate_gse_score("MTNGH", source_url=URL_B)
    assert mine.source.origin == SourceOrigin.USER_SUBMITTED and mine.source.url == URL_B

    default = scoring.get_company_score_breakdown("MTNGH", MarketIdentifier.GH_GSE)
    assert default.source.url == entry["source_url"]
    history = scoring.get_company_score_history("MTNGH", MarketIdentifier.GH_GSE).history
    assert [h.source.url for h in history] == [entry["source_url"]]


def test_claim_scores_carry_confidence_and_caveat_text():
    scoring = ScoringService(gse_service=_gse({URL_A: REPORT_A}))
    for claim in scoring.calculate_gse_score("GCB", source_url=URL_A).claim_scores:
        assert claim.confidence is not None
        assert len(claim.caveats) == claim.caveats_count


# ── Download safety ────────────────────────────────────────

@pytest.fixture
def dns(monkeypatch):
    table = {"reports.example": PUBLIC_IP, "internal.example": "10.0.0.5"}

    def fake(host, port, **_):
        return [(2, 1, 6, "", (table.get(host, PUBLIC_IP), port))]

    monkeypatch.setattr(security.socket, "getaddrinfo", fake)
    return table


def _serve(handler):
    seen = []

    def wrapped(request):
        seen.append(request)
        return handler(request)

    return httpx.MockTransport(wrapped), seen


def test_download_connects_to_the_validated_address(dns):
    transport, seen = _serve(lambda r: httpx.Response(200, content=b"ok", headers={"content-type": "text/html"}))
    body, _ = security.safe_download_document("https://reports.example/r.html", transport=transport)
    assert body == b"ok"
    assert seen[0].url.host == PUBLIC_IP
    assert seen[0].headers["host"] == "reports.example"
    assert seen[0].extensions["sni_hostname"] == "reports.example"


@pytest.mark.parametrize("target", [
    "http://169.254.169.254/latest/meta-data/",
    "http://127.0.0.1/admin",
    "https://internal.example/secret",
    "http://[::ffff:10.0.0.1]/x",
])
def test_redirect_to_internal_address_is_refused(dns, target):
    transport, seen = _serve(lambda r: httpx.Response(302, headers={"location": target}))
    with pytest.raises(SSRFSecurityError):
        security.safe_download_document("https://reports.example/r.pdf", transport=transport)
    assert len(seen) == 1  # the internal target was never contacted


def test_redirect_without_a_target_is_an_error_not_a_crash(dns):
    transport, _ = _serve(lambda r: httpx.Response(302))
    with pytest.raises(httpx.HTTPStatusError):
        security.safe_download_document("https://reports.example/r.pdf", transport=transport)


def test_redirect_loop_is_bounded(dns):
    transport, seen = _serve(lambda r: httpx.Response(302, headers={"location": "https://reports.example/again"}))
    with pytest.raises(SecurityValidationError, match="redirects"):
        security.safe_download_document("https://reports.example/r.pdf", transport=transport)
    assert len(seen) == security.MAX_REDIRECTS + 1


@pytest.mark.parametrize("response,message", [
    (httpx.Response(200, content=b"x" * 2048, headers={"content-type": "application/pdf"}), "maximum allowed size"),
    (httpx.Response(200, content=b"PK", headers={"content-type": "application/zip"}), "not permitted"),
])
def test_oversized_and_wrong_type_downloads_are_refused(dns, response, message):
    transport, _ = _serve(lambda r: response)
    with pytest.raises(SecurityValidationError, match=message):
        security.safe_download_document("https://reports.example/r", max_bytes=1024, transport=transport)


@pytest.mark.parametrize("url", [
    "https://example.com:8080/r.pdf",
    "https://example.com:22/r.pdf",
    "https://user:secret@example.com/r.pdf",
    "https://example.com\\@10.0.0.1/r.pdf",
    "https://example.com/r\r\nHost: x",
    "http://metadata.google.internal/x",
    "http://100.64.0.1/x",
    "http://[::1]/x",
    "https://example.com/" + "a" * 3000,
])
def test_unsafe_urls_are_refused_without_network(url, monkeypatch):
    monkeypatch.setattr(security.socket, "getaddrinfo", MagicMock(side_effect=AssertionError("network used")))
    with pytest.raises(SecurityValidationError):
        security.validate_url_format(url)


def test_error_text_does_not_reveal_internal_addresses(dns):
    with pytest.raises(SSRFSecurityError) as err:
        security.validate_external_url("https://internal.example/x")
    assert "10.0.0.5" not in str(err.value)


# ── API protection ─────────────────────────────────────────

def _limited_app(**limits):
    api = FastAPI()
    state = {"now": 0, "peak": 0}

    @api.get("/api/v1/companies/{ticker}")
    def light(ticker: str):
        return {"ok": True}

    @api.get("/api/v1/companies/{ticker}/score")
    async def heavy(ticker: str):
        state["now"] += 1
        state["peak"] = max(state["peak"], state["now"])
        await asyncio.sleep(0.05)
        state["now"] -= 1
        return {"ok": True}

    @api.get("/boom")
    def boom():
        raise RuntimeError("secret detail")

    api.add_middleware(RateLimitMiddleware, **limits)
    api.add_middleware(SecurityHeadersMiddleware, hsts=True)
    api.add_middleware(CORSMiddleware, allow_origins=["https://site.example"])
    return api, state


def test_rate_limit_ignores_forged_forwarded_header_and_keeps_cors():
    api, _ = _limited_app(requests_per_minute=2)
    c = TestClient(api)
    codes, last = [], None
    for i in range(3):
        last = c.get("/api/v1/companies/A", headers={"X-Forwarded-For": f"1.1.1.{i}", "Origin": "https://site.example"})
        codes.append(last.status_code)
    assert codes == [200, 200, 429]
    assert last.json()["error"] == "rate_limited"
    assert int(last.headers["retry-after"]) >= 1
    assert last.headers["access-control-allow-origin"] == "https://site.example"


def test_rate_limit_reads_the_entry_written_by_the_trusted_proxy():
    api, _ = _limited_app(requests_per_minute=1, trusted_proxy_hops=1)
    c = TestClient(api)
    path = "/api/v1/companies/A"
    assert c.get(path, headers={"X-Forwarded-For": "9.9.9.9, 1.1.1.1"}).status_code == 200
    assert c.get(path, headers={"X-Forwarded-For": "8.8.8.8, 1.1.1.1"}).status_code == 429  # forged left part
    assert c.get(path, headers={"X-Forwarded-For": "1.1.1.2"}).status_code == 200


def test_simultaneous_analyses_are_capped():
    api, state = _limited_app(max_concurrent_analyses=2)

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(api), base_url="http://t") as c:
            return await asyncio.gather(*(c.get("/api/v1/companies/A/score") for _ in range(6)))

    assert {r.status_code for r in asyncio.run(run())} == {200}
    assert state["peak"] == 2


def test_unexpected_errors_are_generic():
    api, _ = _limited_app()
    r = TestClient(api).get("/boom", headers={"Origin": "https://site.example"})
    assert r.status_code == 500 and "secret" not in r.text
    assert r.headers["access-control-allow-origin"] == "https://site.example"


def test_heavy_routes_are_recognised():
    assert is_heavy("/api/v1/companies/AAPL/score/breakdown")
    assert is_heavy("/api/v1/gse/companies/MTNGH/analyze")
    assert is_heavy("/api/v1/companies/AAPL/filings/latest/document/sections")
    assert not is_heavy("/api/v1/companies/AAPL/score/history")
    assert not is_heavy("/api/v1/gse/companies")


def test_security_headers_present():
    headers = TestClient(app).get("/health").headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in headers["content-security-policy"]


def test_list_settings_accept_json_and_commas():
    assert Settings(CORS_ALLOW_ORIGINS="https://a.example/, https://b.example").CORS_ALLOW_ORIGINS == [
        "https://a.example", "https://b.example"]
    assert Settings(ALLOWED_HOSTS='["api.example"]').ALLOWED_HOSTS == ["api.example"]


def test_cache_drops_least_recently_used():
    cache = BoundedCache(2)
    cache["a"], cache["b"] = 1, 2
    assert cache["a"] == 1
    cache["c"] = 3
    assert "b" not in cache and set(cache) == {"a", "c"}


def test_vercel_defaults_are_safe():
    """On Vercel the API must start in production mode and limit each visitor separately, without extra settings."""
    import os
    import subprocess
    import sys

    code = "from app.utils.config import Settings; s = Settings(_env_file=None); print(s.is_production, s.TRUSTED_PROXY_HOPS, *s.CORS_ALLOW_ORIGINS)"
    base = {k: v for k, v in os.environ.items() if k not in ("VERCEL", "APP_ENV", "TRUSTED_PROXY_HOPS", "CORS_ALLOW_ORIGINS")}
    run = lambda env: subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True).stdout.split()
    assert run({**base, "VERCEL": "1"}) == ["True", "1", "https://substantia-seven.vercel.app"]
    assert run(base)[:3] == ["False", "0", "http://localhost:3000"]

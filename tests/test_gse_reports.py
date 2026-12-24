"""The catalogue of checked Ghana reports, and what happens when a report can't be downloaded."""

import httpx
import pytest

from app.models.market import DocumentSourceType, SourceOrigin
from app.services.gse_directory import SAVED_COMPANIES
from app.services.gse_reports import KNOWN_PUBLIC_REPORTS
from app.services.gse_service import GSEService
from app.utils.exceptions import SSRFSecurityError
from app.utils.security import DOWNLOAD_HEADERS, validate_url_format

ENTRIES = [(t, e) for t, entries in KNOWN_PUBLIC_REPORTS.items() for e in entries]


@pytest.fixture
def offline():
    def refuse(request):
        raise httpx.ConnectError("offline", request=request)

    return GSEService(http_client=httpx.Client(transport=httpx.MockTransport(refuse)))


@pytest.mark.parametrize("ticker,entry", ENTRIES, ids=[f"{t}-{e['reporting_period']}" for t, e in ENTRIES])
def test_entry_is_usable(ticker, entry):
    assert ticker in SAVED_COMPANIES
    assert DocumentSourceType(entry["source_type"])
    assert entry["reporting_period"] in entry["title"]
    assert entry["source_url"].startswith("https://")
    # Matched by exact URL, so validation must leave it unchanged
    assert validate_url_format(entry["source_url"]) == entry["source_url"]


def test_entries_are_unique_and_newest_first():
    urls = [e["source_url"] for _, e in ENTRIES]
    assert len(urls) == len(set(urls))
    for entries in KNOWN_PUBLIC_REPORTS.values():
        periods = [e["reporting_period"] for e in entries]
        assert periods == sorted(periods, reverse=True)


def test_every_catalogued_company_offers_its_reports(offline):
    listing = offline.get_listed_companies()
    assert set(listing.with_reports) == set(KNOWN_PUBLIC_REPORTS)
    for ticker, entries in KNOWN_PUBLIC_REPORTS.items():
        docs = offline.discover_company_documents(ticker).documents
        assert [d.source_url for d in docs] == [e["source_url"] for e in entries]
        assert {d.source_origin for d in docs} == {SourceOrigin.VERIFIED_CATALOG}


def _failing(offline, error):
    def fetch(url):
        raise error

    offline._document_fetcher = fetch
    return offline.retrieve_document_from_url("GCB", "https://reports.example/r.pdf")


def test_site_that_blocks_downloads_is_explained(offline):
    request = httpx.Request("GET", "https://reports.example/r.pdf")
    doc = _failing(offline, httpx.HTTPStatusError("no", request=request, response=httpx.Response(403, request=request)))
    assert doc.retrieval_status == "failed"
    assert "doesn't let Substantia download it" in doc.error_message


def test_unexpected_download_failure_is_reported_without_detail(offline):
    doc = _failing(offline, httpx.InvalidURL("secret detail"))
    assert doc.retrieval_status == "failed"
    assert "secret" not in doc.error_message


def test_unsafe_target_is_still_refused(offline):
    with pytest.raises(SSRFSecurityError):
        _failing(offline, SSRFSecurityError("internal"))


def test_downloads_identify_the_app_plainly():
    # Some company sites drop browser-style names, and the app must never pose as a browser
    assert DOWNLOAD_HEADERS["User-Agent"].startswith("Substantia/")
    assert "Mozilla" not in DOWNLOAD_HEADERS["User-Agent"]

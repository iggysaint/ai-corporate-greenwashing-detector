"""The catalogue of checked Ghana reports, and what happens when a report can't be downloaded."""

import hashlib
import re

import httpx
import pytest

from app.models.market import DocumentSourceType, SourceOrigin
from app.services import gse_service
from app.services.gse_directory import SAVED_COMPANIES
from app.services.gse_reports import KNOWN_PUBLIC_REPORTS
from app.services.gse_service import SCANS_DIR, GSEService
from app.services.scoring_service import ScoringService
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


SCANS = [(t, e) for t, e in ENTRIES if "scan_text" in e]


def test_every_stored_scan_belongs_to_one_entry():
    names = [e["scan_text"] for _, e in SCANS]
    assert sorted(names) == sorted(p.name for p in SCANS_DIR.iterdir())


@pytest.mark.parametrize("ticker,entry", SCANS, ids=[e["scan_text"] for _, e in SCANS])
def test_stored_scan_names_its_company_and_year(ticker, entry):
    digest, _, text = (SCANS_DIR / entry["scan_text"]).read_text(encoding="utf-8").partition("\n")
    assert re.fullmatch(r"[0-9a-f]{64}", digest)
    assert SAVED_COMPANIES[ticker][0].split()[0].lower() in text.lower()
    assert f"31 December {entry['reporting_period']}" in text


def _scan_setup(offline, monkeypatch, tmp_path, stored_pdf):
    ticker, entry = SCANS[0]
    monkeypatch.setattr(gse_service, "SCANS_DIR", tmp_path)
    page = "The Company collected 600 tons of waste from beaches during the year under review with its partners."
    (tmp_path / entry["scan_text"]).write_text(f"{hashlib.sha256(stored_pdf).hexdigest()}\n{page}\f{page}", encoding="utf-8")
    offline._document_fetcher = lambda url: (b"%PDF-1.4 scan", "application/pdf")
    return offline.retrieve_document_from_url(ticker, entry["source_url"])


def test_stored_scan_is_used_and_labelled(offline, monkeypatch, tmp_path):
    doc = _scan_setup(offline, monkeypatch, tmp_path, b"%PDF-1.4 scan")
    assert (doc.retrieval_status, doc.scanned, doc.page_count) == ("retrieved", True, 2)
    assert "600 tons" in doc.text_content


def test_stored_scan_is_refused_when_the_file_changed(offline, monkeypatch, tmp_path):
    doc = _scan_setup(offline, monkeypatch, tmp_path, b"%PDF-1.4 another file")
    assert doc.retrieval_status == "failed"
    assert "has changed" in doc.error_message


def test_scan_label_reaches_the_score(monkeypatch):
    ticker, entry = SCANS[0]
    service = GSEService()
    service._live_retry_at = float("inf")
    digest, _, _ = (SCANS_DIR / entry["scan_text"]).read_text(encoding="utf-8").partition("\n")
    monkeypatch.setattr(gse_service.hashlib, "sha256", _fixed_digest(digest, hashlib.sha256))
    service._document_fetcher = lambda url: (b"%PDF-1.4 scan", "application/pdf")
    assert ScoringService(gse_service=service).calculate_gse_score(ticker, source_url=entry["source_url"]).source.scanned


def _fixed_digest(digest, real):
    class Fixed:
        def hexdigest(self):
            return digest

    return lambda data=b"": Fixed() if data == b"%PDF-1.4 scan" else real(data)

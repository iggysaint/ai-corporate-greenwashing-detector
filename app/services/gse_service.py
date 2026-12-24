"""Ghana Stock Exchange (GSE) Company Discovery & Document Retrieval Service.

Provides company identification, listing discovery, and document retrieval for
companies listed on the Ghana Stock Exchange. Uses the Kwayisi community API
(https://dev.kwayisi.org/apis/gse) for company metadata and listing data.

Document retrieval supports HTML and PDF formats from company investor relations
pages and public report aggregators.

IMPORTANT DISCLAIMER:
    This service retrieves publicly available corporate disclosures for analysis.
    Missing documents represent a data limitation, NOT evidence of wrongdoing.
    Companies may publish sustainability information through channels not covered
    by this service.
"""

import hashlib
import io
import logging
import re
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import httpx
from pypdf import PdfReader

from app.models.company import Company
from app.models.document import Document, DocumentSection
from app.models.filing import SECFiling
from app.models.market import (
    DocumentSourceType,
    GSEAnalysisResponse,
    GSECompany,
    GSECompanyDetailResponse,
    GSECompanyListResponse,
    GSEDocumentResponse,
    MarketDocument,
    MarketIdentifier,
    SourceOrigin,
)
from app.services.claims_service import ClaimsService, get_claims_service
from app.services.gse_directory import SAVED_COMPANIES
from app.services.gse_reports import KNOWN_PUBLIC_REPORTS
from app.services.evidence_service import EvidenceService, get_evidence_service
from app.services.llm_service import LLMService, get_llm_service
from app.utils.cache import BoundedCache
from app.utils.config import Settings, get_settings
from app.utils.exceptions import SecurityValidationError
from app.utils.security import safe_download_document, validate_url_format
from app.utils.text import rebuild_paragraphs

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────────────────

GSE_API_BASE_URL = "https://dev.kwayisi.org/apis/gse"
GSE_API_EQUITIES_URL = f"{GSE_API_BASE_URL}/equities"

# User-Agent for GSE API requests (no personal contact details are sent to this third party)
GSE_USER_AGENT = "Substantia/1.0"

# Separates PDF pages inside extracted text, so evidence can be traced to a page
PAGE_BREAK = "\f"

# Stored readings of scanned reports, named by `scan_text` in the catalogue
SCANS_DIR = Path(__file__).resolve().parent.parent / "scans"
HTML_BLOCKS = ["p", "div", "li", "ul", "ol", "table", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "blockquote", "title"]

# PDF reading limits
MAX_PDF_PAGES = 600
MAX_PDF_PARSE_SECONDS = 150.0

# Maximum companies to return in a listing
MAX_COMPANIES = 200

# Timeout for external HTTP requests
GSE_REQUEST_TIMEOUT = 12.0
GSE_CONNECT_TIMEOUT = 4.0
# After a failed connection, use the saved list for this long instead of making every visitor wait
GSE_RETRY_AFTER_SECONDS = 600.0

# Ghana-specific ESG sector keywords for contextual enrichment
GHANA_ESG_SECTORS = {
    "mining": ["galamsey", "illegal mining", "artisanal mining", "mineral rights", "tailings"],
    "agriculture": ["cocoa", "palm oil", "deforestation", "smallholder", "fair trade"],
    "oil_and_gas": ["oil spill", "gas flaring", "offshore drilling", "petroleum"],
    "banking": ["financial inclusion", "mobile money", "microfinance"],
    "telecommunications": ["digital inclusion", "e-waste", "tower emissions"],
    "manufacturing": ["industrial waste", "effluent", "occupational safety"],
}


# ─────────────────────────────────────────────────────────
# Exceptions
# ─────────────────────────────────────────────────────────

class GSEServiceError(Exception):
    """Base exception for GSE service operations."""


class GSETickerValidationError(GSEServiceError):
    """Raised when a GSE ticker symbol is empty or fails format validation."""


class GSEConnectionError(GSEServiceError):
    """Raised when the GSE API is unreachable."""


class GSECompanyNotFoundError(GSEServiceError):
    """Raised when a company cannot be found on the GSE."""


class GSEDocumentRetrievalError(GSEServiceError):
    """Raised when a document cannot be retrieved for a GSE company."""


class GSEDocumentSourceRequiredError(GSEDocumentRetrievalError):
    """Raised when no document URL is provided and no curated public report exists for the GSE company."""


class GSEDocumentParsingError(GSEServiceError):
    """Raised when a retrieved document cannot be parsed."""


# ─────────────────────────────────────────────────────────
# Ticker Validation
# ─────────────────────────────────────────────────────────

def normalize_gse_ticker(ticker: str) -> str:
    """Normalize and validate a GSE ticker symbol.

    GSE tickers are uppercase alphanumeric, typically 2-10 characters.
    Examples: MTNGH, GCB, GOIL, TOTAL, EGL, SCB
    """
    clean = ticker.strip().upper()
    if not clean:
        raise GSETickerValidationError("GSE ticker symbol cannot be empty")
    if not re.match(r"^[A-Z0-9]{1,10}$", clean):
        raise GSETickerValidationError(
            f"Invalid GSE ticker format: '{ticker}'. Expected 1-10 uppercase alphanumeric characters."
        )
    return clean


# ─────────────────────────────────────────────────────────
# PDF Text Extraction
# ─────────────────────────────────────────────────────────

def extract_text_from_pdf(pdf_bytes: bytes) -> Tuple[str, int]:
    """Extract text from PDF bytes.

    Returns:
        Tuple of (extracted_text, page_count).

    Stops at a page count and a time limit, so a hostile or enormous file cannot hold a worker.
    """
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        page_count = len(reader.pages)
        if page_count > MAX_PDF_PAGES:
            raise GSEDocumentParsingError(f"The PDF has {page_count} pages; the limit is {MAX_PDF_PAGES}")
        deadline = time.monotonic() + MAX_PDF_PARSE_SECONDS
        text_parts = []
        for page in reader.pages:
            if time.monotonic() > deadline:
                raise GSEDocumentParsingError("The PDF took too long to read")
            # Keep a slot for every page, even blank ones, so page numbers stay correct
            text_parts.append(rebuild_paragraphs(page.extract_text() or ""))

        full_text = PAGE_BREAK.join(text_parts)

        # Basic cleaning: collapse excessive whitespace
        full_text = re.sub(r"[ \t]+", " ", full_text)
        full_text = re.sub(r"\n{3,}", "\n\n", full_text)

        return (full_text if full_text.strip() else ""), page_count
    except GSEDocumentParsingError:
        raise
    except Exception as err:
        logger.error("PDF text extraction failed: %s", err)
        raise GSEDocumentParsingError("Failed to extract text from PDF: it may be damaged or encrypted") from err


def read_stored_scan(name: str, pdf_bytes: bytes) -> Tuple[str, int]:
    """Return the stored reading of a scanned report, if `pdf_bytes` is exactly the file that was read.

    Scans hold pictures of pages, and reading those takes minutes, so it is done once by `scripts/read_scan.py`.
    The first line of the stored file is the SHA-256 of the PDF it came from.
    """
    digest, _, text = (SCANS_DIR / name).read_text(encoding="utf-8").partition("\n")
    if hashlib.sha256(pdf_bytes).hexdigest() != digest:
        raise GSEDocumentParsingError("This scanned report has changed since Substantia read it, so it can't be assessed")
    pages = text.split(PAGE_BREAK)
    return PAGE_BREAK.join(rebuild_paragraphs(page) for page in pages), len(pages)


def extract_text_from_html(html_content: str) -> str:
    """Extract clean text from HTML content.

    Uses BeautifulSoup to parse HTML and extract visible text.
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        logger.warning("BeautifulSoup not installed — HTML text extraction unavailable.")
        return ""

    try:
        soup = BeautifulSoup(html_content, "lxml")

        # Remove script and style elements
        for element in soup(["script", "style", "noscript", "meta", "link"]):
            element.decompose()

        # Blank lines between blocks only: a bold word inside a sentence must not split it
        for block in soup.find_all(HTML_BLOCKS):
            block.insert_before("\n\n")
            block.insert_after("\n\n")
        for br in soup.find_all("br"):
            br.replace_with("\n")
        text = soup.get_text()

        # Clean up excessive whitespace
        text = re.sub(r"[^\S\n]+", " ", text)
        text = re.sub(r" ?\n ?", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)

        return text.strip()
    except Exception as err:
        logger.error("HTML text extraction failed: %s", err)
        raise GSEDocumentParsingError(f"Failed to extract text from HTML: {err}") from err


# ─────────────────────────────────────────────────────────
# GSE Service
# ─────────────────────────────────────────────────────────

class GSEService:
    """Ghana Stock Exchange company discovery and document retrieval service.

    Uses the Kwayisi community API for GSE company metadata and listing data.
    Supports document retrieval from company websites and public report aggregators.
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        http_client: Optional[httpx.Client] = None,
        document_fetcher: Optional[Callable[[str], Tuple[bytes, str]]] = None,
        claims_service: Optional[ClaimsService] = None,
        evidence_service: Optional[EvidenceService] = None,
        llm_service: Optional[LLMService] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._custom_client = http_client is not None
        self._client = http_client or httpx.Client(
            timeout=httpx.Timeout(GSE_REQUEST_TIMEOUT, connect=GSE_CONNECT_TIMEOUT),
            transport=httpx.HTTPTransport(local_address="0.0.0.0"),  # IPv4: cloud hosts often have no IPv6 route
            headers={
                "User-Agent": GSE_USER_AGENT,
                "Accept": "application/json",
            },
            follow_redirects=True,  # fixed listings API only; report downloads use safe_download_document
        )
        self._document_fetcher = document_fetcher
        self.claims_service = claims_service or get_claims_service()
        self.evidence_service = evidence_service or get_evidence_service()
        self.llm_service = llm_service or get_llm_service()

        # In-memory caches
        self._company_cache: Dict[str, GSECompany] = BoundedCache(512)
        self._listing_cache: Optional[List[GSECompany]] = None
        self._live_retry_at = 0.0
        self._document_cache: Dict[str, MarketDocument] = BoundedCache(24)

    def close(self) -> None:
        """Close the HTTP client if owned by this instance."""
        if not self._custom_client and self._client:
            self._client.close()

    def __enter__(self) -> "GSEService":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()

    def clear_cache(self) -> None:
        """Clear all in-memory caches."""
        self._company_cache.clear()
        self._listing_cache = None
        self._live_retry_at = 0.0
        self._document_cache.clear()

    # ──────────────────────────────────────────────────────
    # Document ID Generation
    # ──────────────────────────────────────────────────────

    @staticmethod
    def generate_document_id(
        ticker: str,
        source_type: str,
        period: str = "",
        source_url: str = "",
    ) -> str:
        """Generate a deterministic document identifier.

        The source URL is part of the identity: two reports for the same issuer, type and period are
        different documents, and one must never be served from the other's cache entry.
        """
        seed = f"gse_{ticker}_{source_type}_{period}".lower()
        if source_url:
            seed = f"{seed}_{source_url.strip()}"  # URL paths are case-sensitive
        digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
        return f"doc_gse_{digest}"

    @staticmethod
    def _page_sections(doc: MarketDocument) -> List[DocumentSection]:
        """One section per PDF page ("page_12"), so claims and evidence can cite the page they came from."""
        text = doc.text_content or ""
        pages = text.split(PAGE_BREAK)
        sections: List[DocumentSection] = []
        position = 0
        for number, page in enumerate(pages, start=1):
            if page.strip():
                paged = len(pages) > 1
                sections.append(
                    DocumentSection(
                        section_id=f"page_{number}" if paged else "full_report",
                        section_title=f"page {number}" if paged else doc.title,
                        section_type="business",
                        text=page,
                        start_position=position,
                        end_position=position + len(page),
                        word_count=len(page.split()),
                    )
                )
            position += len(page) + 1
        return sections

    @staticmethod
    def find_curated_report(ticker: str, source_url: str) -> Optional[Dict[str, str]]:
        """Return the verified catalogue entry for this exact report, if there is one."""
        for entry in KNOWN_PUBLIC_REPORTS.get(ticker, []):
            if entry.get("source_url") == source_url.strip():
                return entry
        return None

    # ──────────────────────────────────────────────────────
    # Company Discovery
    # ──────────────────────────────────────────────────────

    def get_listed_companies(self) -> GSECompanyListResponse:
        """Retrieve all companies currently listed on the Ghana Stock Exchange.

        Uses the Kwayisi community API: GET /apis/gse/equities

        Returns:
            GSECompanyListResponse with all discovered companies.

        Raises:
            GSEConnectionError: If the GSE API is unreachable.
            GSEServiceError: If the API response is malformed.
        """
        if self._listing_cache is not None:
            return self._listing(self._listing_cache)

        if time.monotonic() < self._live_retry_at:
            return self._saved_listing()
        try:
            response = self._client.get(GSE_API_EQUITIES_URL)
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError) as err:
            self._pause_live(err)
            return self._saved_listing()

        companies = [self._with_saved_details(c) for c in self._parse_equities_response(data)]
        self._listing_cache = companies

        # Populate individual company cache
        for company in companies:
            self._company_cache[company.ticker] = company

        return self._listing(companies)

    @staticmethod
    def _listing(companies: List[GSECompany], saved: bool = False) -> GSECompanyListResponse:
        return GSECompanyListResponse(
            companies=companies,
            total_count=len(companies),
            saved_list=saved,
            with_reports=[c.ticker for c in companies if c.ticker in KNOWN_PUBLIC_REPORTS],
        )

    def _pause_live(self, err: Exception) -> None:
        logger.warning("Live GSE listings unavailable, using the saved list: %s", err)
        self._live_retry_at = time.monotonic() + GSE_RETRY_AFTER_SECONDS

    @staticmethod
    def _saved_company(ticker: str) -> Optional[GSECompany]:
        entry = SAVED_COMPANIES.get(ticker)
        return GSECompany(ticker=ticker, company_name=entry[0], sector=entry[1]) if entry else None

    def _saved_listing(self) -> GSECompanyListResponse:
        return self._listing([self._saved_company(t) for t in SAVED_COMPANIES], saved=True)

    def _with_saved_details(self, company: GSECompany) -> GSECompany:
        """The live list often gives the symbol in place of the name; fill in the real one when it is known."""
        saved = self._saved_company(company.ticker)
        if saved and company.company_name == company.ticker:
            return company.model_copy(update={"company_name": saved.company_name, "sector": company.sector or saved.sector})
        return company

    def get_company_by_ticker(self, ticker: str) -> GSECompany:
        """Look up a GSE company by its ticker symbol.

        First checks the in-memory cache for an enriched company record.
        If only basic listing data is present, queries the specific equity endpoint
        to fetch full details (company name, sector, shares, market cap, website).

        Raises:
            GSECompanyNotFoundError: If the company is not found on the GSE.
        """
        clean_ticker = normalize_gse_ticker(ticker)

        # Check cache: return if already enriched with sector or registered company name
        cached = self._company_cache.get(clean_ticker)
        if cached and (cached.sector or cached.shares_outstanding or cached.company_name != clean_ticker):
            return cached

        saved = self._saved_company(clean_ticker)
        if time.monotonic() < self._live_retry_at:
            if saved:
                return saved
            raise GSEConnectionError("The Ghana Stock Exchange listings service can't be reached right now.")

        # Try specific equity endpoint to get enriched metadata
        try:
            url = f"{GSE_API_EQUITIES_URL}/{clean_ticker}"
            response = self._client.get(url)

            if response.status_code == 200:
                data = response.json()
                company = self._parse_single_equity(data, clean_ticker)
                if company:
                    self._company_cache[clean_ticker] = company
                    return company

            # If specific endpoint returned non-200, return cached listing if available
            if cached:
                return cached

            # Otherwise try full listing search
            listing = self.get_listed_companies()
            for c in listing.companies:
                if c.ticker == clean_ticker:
                    return c

            raise GSECompanyNotFoundError(
                f"Company with ticker '{clean_ticker}' not found on the Ghana Stock Exchange"
            )

        except (httpx.ConnectError, httpx.TimeoutException) as err:
            self._pause_live(err)
            if cached or saved:
                return cached or saved
            raise GSEConnectionError("The Ghana Stock Exchange listings service can't be reached right now.") from err
        except GSECompanyNotFoundError:
            raise
        except GSEServiceError:
            raise
        except Exception as err:
            if cached:
                return cached
            raise GSEServiceError(f"Error looking up GSE company '{clean_ticker}': {err}") from err

    # ──────────────────────────────────────────────────────
    # Document Discovery & Retrieval
    # ──────────────────────────────────────────────────────

    def discover_company_documents(
        self,
        ticker: str,
    ) -> GSECompanyDetailResponse:
        """Discover available corporate documents for a GSE-listed company.

        Checks the verified public reports catalog for known issuer disclosures
        (e.g., Scancom PLC / MTN Ghana annual reports). If not cataloged, generates
        document stubs indicating pending retrieval via manual URL submission,
        clearly reflecting the data limitation that GSE has no centralized EDGAR-like repository.

        Returns:
            GSECompanyDetailResponse with company info and document records.
        """
        company = self.get_company_by_ticker(ticker)
        documents: List[MarketDocument] = []

        # 1. Check verified public documents catalog
        known_entries = KNOWN_PUBLIC_REPORTS.get(company.ticker, [])
        for entry in known_entries:
            doc_id = self.generate_document_id(
                company.ticker,
                entry["source_type"],
                entry.get("reporting_period", ""),
                entry.get("source_url", ""),
            )
            if doc_id in self._document_cache:
                documents.append(self._document_cache[doc_id])
            else:
                documents.append(
                    MarketDocument(
                        document_id=doc_id,
                        company_ticker=company.ticker,
                        company_name=company.company_name,
                        market=MarketIdentifier.GH_GSE,
                        source_type=DocumentSourceType(entry["source_type"]),
                        title=entry["title"],
                        reporting_period=entry.get("reporting_period"),
                        publication_date=entry.get("publication_date"),
                        source_url=entry.get("source_url"),
                        source_origin=SourceOrigin.VERIFIED_CATALOG,
                        scanned="scan_text" in entry,
                        retrieval_status="pending",
                        format=entry.get("format", "unknown"),
                    )
                )

        # 2. If no verified entries found, generate standard expected document stubs
        if not documents:
            annual_doc = MarketDocument(
                document_id=self.generate_document_id(company.ticker, "annual_report"),
                company_ticker=company.ticker,
                company_name=company.company_name,
                market=MarketIdentifier.GH_GSE,
                source_type=DocumentSourceType.ANNUAL_REPORT,
                title=f"{company.company_name} Annual Report",
                retrieval_status="pending",
                format="unknown",
            )
            documents.append(annual_doc)

            sustainability_doc = MarketDocument(
                document_id=self.generate_document_id(company.ticker, "sustainability_report"),
                company_ticker=company.ticker,
                company_name=company.company_name,
                market=MarketIdentifier.GH_GSE,
                source_type=DocumentSourceType.SUSTAINABILITY_REPORT,
                title=f"{company.company_name} Sustainability Report",
                retrieval_status="pending",
                format="unknown",
            )
            documents.append(sustainability_doc)

        return GSECompanyDetailResponse(
            company=company,
            documents=documents,
        )

    def retrieve_document_from_url(
        self,
        ticker: str,
        source_url: str,
        source_type: DocumentSourceType = DocumentSourceType.ANNUAL_REPORT,
        reporting_period: Optional[str] = None,
    ) -> MarketDocument:
        """Retrieve and process a document from a specific URL.

        Supports both HTML and PDF document formats. Automatically detects format
        from Content-Type header and URL extension.

        Args:
            ticker: GSE company ticker symbol.
            source_url: Direct URL to the document.
            source_type: Type of document being retrieved.
            reporting_period: Reporting period (e.g., '2024', 'FY2024').

        Returns:
            MarketDocument with extracted text content.

        Raises:
            GSEDocumentRetrievalError: If the document cannot be downloaded.
            GSEDocumentParsingError: If the document cannot be parsed.
        """
        # Cheap checks first, so an unsafe link is refused before any network request is made
        source_url = validate_url_format(source_url)
        company = self.get_company_by_ticker(ticker)

        # For a report in the verified catalogue, the catalogue decides what the document is
        title = f"{company.company_name} {source_type.value.replace('_', ' ').title()}"
        publication_date = None
        origin = SourceOrigin.USER_SUBMITTED
        scan = None
        curated = self.find_curated_report(company.ticker, source_url)
        if curated:
            title = curated["title"]
            source_type = DocumentSourceType(curated["source_type"])
            reporting_period = curated.get("reporting_period")
            publication_date = curated.get("publication_date")
            origin = SourceOrigin.VERIFIED_CATALOG
            scan = curated.get("scan_text")

        doc_id = self.generate_document_id(
            company.ticker,
            source_type.value,
            reporting_period or "",
            source_url,
        )

        # Check cache
        if doc_id in self._document_cache:
            return self._document_cache[doc_id]

        def failed(message: str) -> MarketDocument:
            return self._build_failed_document(
                doc_id, company, source_type, source_url, reporting_period, message
            )

        # Failure text reaches users: keep it generic and leave the detail in the server log
        fetch = self._document_fetcher or safe_download_document
        try:
            content_bytes, content_type = fetch(source_url)
        except SecurityValidationError as err:
            if "Cannot resolve hostname" in str(err):
                return failed(f"Connection failed: {err}")
            raise
        except httpx.TimeoutException as err:
            logger.warning("Report download timed out: %s", err)
            return failed("The request timed out while downloading the report")
        except httpx.HTTPStatusError as err:
            code = err.response.status_code
            if code in (401, 403, 429):
                return failed(
                    f"The website holding this report doesn't let Substantia download it (HTTP {code}). "
                    "Try a copy on another site, such as the company's own"
                )
            return failed(f"The report host returned HTTP {code}")
        except httpx.HTTPError as err:
            logger.warning("Report download failed: %s", err)
            return failed("Connection failed: the report host could not be reached")
        except Exception:  # an outside server can misbehave in ways no library maps to its own errors
            logger.exception("Report download failed unexpectedly")
            return failed("The report host sent a reply that could not be read")

        # Detect document format
        content_type = content_type.lower()
        doc_format = self._detect_format(source_url, content_type)
        # Trust the file itself over its label: PDFs are often served with a generic content type
        if content_bytes[:1024].lstrip().startswith(b"%PDF-"):
            doc_format = "pdf"
        elif doc_format == "pdf":
            return failed("The link is labelled as a PDF, but the file is not one")

        # Extract text based on format
        text_content = ""
        page_count = None

        try:
            if scan:
                text_content, page_count = read_stored_scan(scan, content_bytes)
            elif doc_format == "pdf":
                text_content, page_count = extract_text_from_pdf(content_bytes)
            elif doc_format == "html":
                text_content = extract_text_from_html(content_bytes.decode("utf-8", errors="replace"))
            else:
                # Attempt HTML extraction as fallback
                text_content = extract_text_from_html(content_bytes.decode("utf-8", errors="replace"))
                if text_content:
                    doc_format = "html"
        except GSEDocumentParsingError as err:
            return self._build_failed_document(
                doc_id, company, source_type, source_url, reporting_period,
                str(err),
            )

        if not text_content or len(text_content.strip()) < 100:
            return self._build_failed_document(
                doc_id, company, source_type, source_url, reporting_period,
                "Document retrieved but contains insufficient extractable text content",
            )

        word_count = len(text_content.split())

        document = MarketDocument(
            document_id=doc_id,
            company_ticker=company.ticker,
            company_name=company.company_name,
            market=MarketIdentifier.GH_GSE,
            source_type=source_type,
            title=title,
            reporting_period=reporting_period,
            publication_date=publication_date,
            source_url=source_url,
            source_origin=origin,
            scanned=bool(scan),
            retrieval_status="retrieved",
            text_content=text_content,
            text_length=len(text_content),
            word_count=word_count,
            page_count=page_count,
            format=doc_format,
        )

        self._document_cache[doc_id] = document
        return document

    # ──────────────────────────────────────────────────────
    # End-to-End Analysis Pipeline
    # ──────────────────────────────────────────────────────

    def analyze_company_document(
        self,
        ticker: str,
        source_url: Optional[str] = None,
        source_type: DocumentSourceType = DocumentSourceType.ANNUAL_REPORT,
        reporting_period: Optional[str] = None,
    ) -> GSEAnalysisResponse:
        """Execute end-to-end sustainability claim extraction, evidence retrieval,
        and consistency evaluation for a GSE company document.

        Pipeline:
            GSECompany -> MarketDocument -> Document -> ClaimsService -> EvidenceService -> LLMService.

        Args:
            ticker: GSE company ticker symbol.
            source_url: Optional direct URL to document. If omitted, uses verified public report if available.
            source_type: Document source type.
            reporting_period: Optional reporting period (e.g. '2024').

        Returns:
            GSEAnalysisResponse with claims, evidence, and consistency evaluations.

        Raises:
            GSECompanyNotFoundError: If ticker not found on GSE.
            GSEDocumentRetrievalError: If document cannot be retrieved or has no extractable text.
        """
        if source_url:
            source_url = validate_url_format(source_url)
        company = self.get_company_by_ticker(ticker)

        # If source_url not provided, look up verified public reports
        if not source_url:
            detail = self.discover_company_documents(ticker)
            available_with_url = [d for d in detail.documents if d.source_url]
            if reporting_period:
                # A period on its own selects that year's report; it never silently falls back to another
                available_with_url = [d for d in available_with_url if d.reporting_period == reporting_period]
            if available_with_url:
                source_url = available_with_url[0].source_url
                source_type = available_with_url[0].source_type
                reporting_period = available_with_url[0].reporting_period
            else:
                raise GSEDocumentSourceRequiredError(
                    f"No document URL specified and no verified public report available for {company.ticker}."
                )

        market_doc = self.retrieve_document_from_url(
            ticker=company.ticker,
            source_url=source_url,
            source_type=source_type,
            reporting_period=reporting_period,
        )

        if market_doc.retrieval_status != "retrieved" or not market_doc.text_content:
            raise GSEDocumentRetrievalError(
                f"Failed to retrieve document for {company.ticker}: {market_doc.error_message or 'No extractable text'}"
            )

        # Adapt MarketDocument to Document for shared analysis pipeline
        sections = self._page_sections(market_doc)

        standard_doc = Document(
            accession_number=market_doc.document_id,
            form_type=market_doc.source_type.value,
            filing_date=market_doc.publication_date or "unknown",
            report_date=market_doc.reporting_period,
            source_url=market_doc.source_url or "",
            title=market_doc.title,
            text=market_doc.text_content,
            word_count=market_doc.word_count or len(market_doc.text_content.split()),
            sections=sections,
        )

        standard_company = Company(
            ticker=company.ticker,
            company_name=company.company_name,
            cik="0000000000",
            exchange="Ghana Stock Exchange",
            sic_description=company.sector,
        )

        filing = SECFiling(
            form_type=market_doc.source_type.value,
            filing_date=market_doc.publication_date or "unknown",
            report_date=market_doc.reporting_period,
            accession_number=market_doc.document_id,
            primary_document=f"{market_doc.document_id}.pdf" if market_doc.format == "pdf" else f"{market_doc.document_id}.html",
            filing_url=market_doc.source_url or "",
            fiscal_year=int(market_doc.reporting_period) if market_doc.reporting_period and market_doc.reporting_period.isdigit() else None,
        )

        # 1. Extract sustainability claims
        raw_claims = self.claims_service.extract_claims_from_document(
            company=standard_company,
            filing=filing,
            document=standard_doc,
        )

        # 2. Filter and evaluate
        evaluations = []
        excluded_count = 0

        for claim in raw_claims:
            is_valid, _ = self.llm_service.is_sustainability_claim(claim)
            if not is_valid:
                excluded_count += 1
                continue

            ev_list = self.evidence_service._search_evidence_for_claim(claim, standard_doc, filing)
            evaluation = self.llm_service.evaluate_claim(claim, ev_list)
            evaluations.append(evaluation)

        summary = self.llm_service._compute_summary(
            evaluations,
            total_claims_extracted=len(raw_claims),
            excluded_claims_count=excluded_count,
        )

        return GSEAnalysisResponse(
            company=company,
            document=market_doc,
            total_claims_extracted=len(raw_claims),
            evaluations=evaluations,
            summary=summary,
            provider_mode=self.llm_service.active_provider_mode,
        )

    # ──────────────────────────────────────────────────────
    # Ghana-Specific ESG Context
    # ──────────────────────────────────────────────────────

    @staticmethod
    def get_ghana_esg_keywords(sector: Optional[str] = None) -> List[str]:
        """Return Ghana-specific ESG keywords, optionally filtered by sector.

        These supplement the global ESG keyword list with terms relevant to
        Ghanaian corporate sustainability disclosures.
        """
        base_keywords = [
            # Environmental — Ghana-specific
            "galamsey", "illegal mining", "water pollution", "deforestation",
            "cocoa sustainability", "artisanal mining", "tailings dam",
            "water stewardship", "biodiversity", "land reclamation",
            # Social — Ghana-specific
            "community development", "local content", "youth employment",
            "financial inclusion", "mobile money", "smallholder",
            "occupational health", "worker safety",
            # Governance — Ghana-specific
            "corporate governance code", "SEC Ghana", "Bank of Ghana",
            "anti-corruption", "beneficial ownership",
        ]

        if sector:
            sector_key = sector.lower().replace(" ", "_")
            for key, keywords in GHANA_ESG_SECTORS.items():
                if key in sector_key or sector_key in key:
                    base_keywords.extend(keywords)

        # Deduplicate while preserving order
        seen = set()
        unique = []
        for kw in base_keywords:
            if kw.lower() not in seen:
                seen.add(kw.lower())
                unique.append(kw)

        return unique

    # ──────────────────────────────────────────────────────
    # Private Helpers
    # ──────────────────────────────────────────────────────

    @staticmethod
    def _parse_equities_response(data) -> List[GSECompany]:
        """Parse the Kwayisi API equities listing response.

        The live Kwayisi API (GET /apis/gse/equities) returns objects like:
            {"name": "MTNGH", "price": 6.61}
        where "name" is actually the ticker symbol.

        Also supports:
        - Object format with explicit "symbol"/"ticker" keys
        - Array format: [company_name, ticker, sector, ...]
        """
        companies: List[GSECompany] = []

        if isinstance(data, list):
            for item in data:
                try:
                    if isinstance(item, dict):
                        # Kwayisi live format: {"name": "TICKER", "price": X}
                        # Or richer: {"symbol": "TICKER", "name": "Full Name", "sector": ...}
                        # Or nested: {"name": "TICKER", "company": {"name": "Full Name", ...}}
                        ticker = item.get("symbol") or item.get("ticker") or item.get("name", "")

                        # Determine company name: prefer nested company.name, then explicit name
                        company_info = item.get("company") if isinstance(item.get("company"), dict) else None
                        if company_info:
                            name = company_info.get("name", ticker)
                            sector = company_info.get("sector") or company_info.get("industry")
                        elif item.get("symbol") or item.get("ticker"):
                            # Has explicit symbol/ticker — name field is actual company name
                            name = item.get("name") or item.get("company_name") or ticker
                            sector = item.get("sector") or item.get("industry")
                        else:
                            # Kwayisi listing format: name IS the ticker
                            name = str(ticker)  # Use ticker as name (will be enriched on detail lookup)
                            sector = item.get("sector") or item.get("industry")

                        if not ticker:
                            continue

                        companies.append(GSECompany(
                            ticker=str(ticker).strip().upper(),
                            company_name=str(name).strip(),
                            sector=sector,
                        ))

                    elif isinstance(item, (list, tuple)) and len(item) >= 2:
                        # Array format: [name, ticker, ...]
                        name = str(item[0]).strip()
                        ticker = str(item[1]).strip().upper()
                        sector = str(item[2]).strip() if len(item) > 2 else None

                        if not ticker:
                            continue

                        companies.append(GSECompany(
                            ticker=ticker,
                            company_name=name,
                            sector=sector if sector else None,
                        ))
                except Exception as err:
                    logger.warning("Skipping malformed GSE equity entry: %s (%s)", item, err)
                    continue

        return companies[:MAX_COMPANIES]

    @staticmethod
    def _parse_single_equity(data, ticker: str) -> Optional[GSECompany]:
        """Parse a single equity response from the Kwayisi API.

        Live Kwayisi format (GET /apis/gse/equities/{symbol}):
            {
                "name": "MTNGH",
                "company": {"name": "Scancom Plc", "sector": "Telecommunications", ...},
                "shares": 13236175050,
                "capital": 87491117080.5,
                ...
            }
        """
        if not data:
            return None

        if isinstance(data, dict):
            # Extract nested company info if present
            company_info = data.get("company") if isinstance(data.get("company"), dict) else None

            if company_info:
                name = company_info.get("name") or ticker
                sector = company_info.get("sector")
                industry = company_info.get("industry")
                website = company_info.get("website")
            else:
                name = data.get("name") or data.get("company_name") or ticker
                sector = data.get("sector")
                industry = data.get("industry")
                website = data.get("website")

            shares = data.get("shares_outstanding") or data.get("shares")
            market_cap = data.get("market_cap") or data.get("capitalization") or data.get("capital")

            return GSECompany(
                ticker=ticker,
                company_name=str(name).strip(),
                sector=sector,
                industry=industry,
                shares_outstanding=int(shares) if shares else None,
                market_cap=float(market_cap) if market_cap else None,
                website=website,
            )

        if isinstance(data, (list, tuple)) and len(data) >= 2:
            name = str(data[0]).strip()
            return GSECompany(
                ticker=ticker,
                company_name=name,
            )

        return None

    @staticmethod
    def _detect_format(url: str, content_type: str) -> str:
        """Detect document format from URL and Content-Type header."""
        url_lower = url.lower()
        if url_lower.endswith(".pdf") or "application/pdf" in content_type:
            return "pdf"
        if any(url_lower.endswith(ext) for ext in (".html", ".htm")) or "text/html" in content_type:
            return "html"
        if "text/plain" in content_type:
            return "text"
        return "unknown"

    @staticmethod
    def _build_failed_document(
        doc_id: str,
        company: GSECompany,
        source_type: DocumentSourceType,
        source_url: str,
        reporting_period: Optional[str],
        error_message: str,
    ) -> MarketDocument:
        """Build a MarketDocument record with failed retrieval status."""
        logger.warning(
            "Document retrieval failed for %s (%s): %s",
            company.ticker, source_url, error_message,
        )
        return MarketDocument(
            document_id=doc_id,
            company_ticker=company.ticker,
            company_name=company.company_name,
            market=MarketIdentifier.GH_GSE,
            source_type=source_type,
            title=f"{company.company_name} {source_type.value.replace('_', ' ').title()}",
            reporting_period=reporting_period,
            source_url=source_url,
            retrieval_status="failed",
            format="unknown",
            error_message=error_message,
        )


# ─────────────────────────────────────────────────────────
# Singleton
# ─────────────────────────────────────────────────────────

_gse_service_instance: Optional[GSEService] = None


def get_gse_service() -> GSEService:
    """Return a singleton instance of GSEService."""
    global _gse_service_instance
    if _gse_service_instance is None:
        _gse_service_instance = GSEService()
    return _gse_service_instance

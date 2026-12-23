"""Main entry point for AI Corporate Greenwashing Detector FastAPI application."""

from typing import Dict
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.company_routes import router as company_router
from app.api.evaluation_routes import router as evaluation_router
from app.api.evidence_routes import router as evidence_router
from app.api.gse_routes import router as gse_router
from app.api.scoring_routes import router as scoring_router
from app.utils.config import settings
from app.utils.http_security import RateLimitMiddleware, SecurityHeadersMiddleware
from app.services.gse_service import (
    GSECompanyNotFoundError,
    GSEConnectionError,
    GSEDocumentParsingError,
    GSEDocumentRetrievalError,
    GSEDocumentSourceRequiredError,
    GSEServiceError,
    GSETickerValidationError,
)
from app.utils.exceptions import (
    ClaimNotFoundError,
    CompanyNotFoundError,
    DocumentParsingError,
    DocumentRetrievalError,
    EvaluationNotFoundError,
    EvidenceNotFoundError,
    FilingNotFoundError,
    SECConnectionError,
    SECRateLimitError,
    SECServiceError,
    SecurityValidationError,
    SSRFSecurityError,
    TickerValidationError,
)

app = FastAPI(
    title=settings.APP_NAME,
    description="Analytical platform for evaluating corporate sustainability claims against SEC filings, Ghana Stock Exchange disclosures, and public corporate reports.",
    version="1.0.0",
    # The interactive docs and schema are a development aid; a public host does not serve them
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

# Middleware added last runs first. CORS is outermost so that error responses (429, 503, 500) also carry
# CORS headers; without them a browser would report a rate limit as a network failure.
if settings.RATE_LIMIT_ENABLED:
    app.add_middleware(
        RateLimitMiddleware,
        requests_per_minute=settings.RATE_LIMIT_PER_MINUTE,
        analyses_per_minute=settings.ANALYSIS_RATE_LIMIT_PER_MINUTE,
        max_concurrent_analyses=settings.MAX_CONCURRENT_ANALYSES,
        trusted_proxy_hops=settings.TRUSTED_PROXY_HOPS,
    )
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ALLOW_ORIGINS,
    allow_credentials=False,  # the API uses no cookies or logins
    allow_methods=["GET", "POST"],
    allow_headers=["Accept", "Content-Type"],
    expose_headers=["Retry-After"],
    max_age=600,
)


# Exception Handlers
@app.exception_handler(TickerValidationError)
def ticker_validation_handler(request: Request, exc: TickerValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc), "error": "invalid_ticker"},
    )


@app.exception_handler(CompanyNotFoundError)
def company_not_found_handler(request: Request, exc: CompanyNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc), "error": "company_not_found"},
    )


@app.exception_handler(FilingNotFoundError)
def filing_not_found_handler(request: Request, exc: FilingNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc), "error": "filing_not_found"},
    )


@app.exception_handler(SECRateLimitError)
def sec_rate_limit_handler(request: Request, exc: SECRateLimitError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": str(exc), "error": "sec_rate_limit"},
    )


@app.exception_handler(SECConnectionError)
def sec_connection_handler(request: Request, exc: SECConnectionError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": str(exc), "error": "sec_connection_error"},
    )


@app.exception_handler(SECServiceError)
def sec_service_handler(request: Request, exc: SECServiceError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"detail": str(exc), "error": "sec_service_error"},
    )


@app.exception_handler(DocumentRetrievalError)
def document_retrieval_handler(request: Request, exc: DocumentRetrievalError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"detail": str(exc), "error": "document_retrieval_error"},
    )


@app.exception_handler(DocumentParsingError)
def document_parsing_handler(request: Request, exc: DocumentParsingError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": str(exc), "error": "document_parsing_error"},
    )


@app.exception_handler(ClaimNotFoundError)
def claim_not_found_handler(request: Request, exc: ClaimNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc), "error": "claim_not_found"},
    )


@app.exception_handler(EvidenceNotFoundError)
def evidence_not_found_handler(request: Request, exc: EvidenceNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc), "error": "evidence_not_found"},
    )


@app.exception_handler(EvaluationNotFoundError)
def evaluation_not_found_handler(request: Request, exc: EvaluationNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc), "error": "evaluation_not_found"},
    )


@app.exception_handler(SSRFSecurityError)
def ssrf_security_handler(request: Request, exc: SSRFSecurityError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_403_FORBIDDEN,
        content={"detail": str(exc), "error": "ssrf_security_violation"},
    )


@app.exception_handler(SecurityValidationError)
def security_validation_handler(request: Request, exc: SecurityValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc), "error": "security_validation_error"},
    )


# ── GSE Exception Handlers ──────────────────────────────

@app.exception_handler(GSETickerValidationError)
def gse_ticker_validation_handler(request: Request, exc: GSETickerValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc), "error": "invalid_gse_ticker"},
    )


@app.exception_handler(GSEDocumentSourceRequiredError)
def gse_document_source_required_handler(request: Request, exc: GSEDocumentSourceRequiredError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": str(exc), "error": "gse_document_source_required"},
    )


@app.exception_handler(GSECompanyNotFoundError)
def gse_company_not_found_handler(request: Request, exc: GSECompanyNotFoundError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc), "error": "gse_company_not_found"},
    )


@app.exception_handler(GSEConnectionError)
def gse_connection_handler(request: Request, exc: GSEConnectionError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": str(exc), "error": "gse_connection_error"},
    )


@app.exception_handler(GSEDocumentRetrievalError)
def gse_document_retrieval_handler(request: Request, exc: GSEDocumentRetrievalError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"detail": str(exc), "error": "gse_document_retrieval_error"},
    )


@app.exception_handler(GSEDocumentParsingError)
def gse_document_parsing_handler(request: Request, exc: GSEDocumentParsingError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": str(exc), "error": "gse_document_parsing_error"},
    )


@app.exception_handler(GSEServiceError)
def gse_service_handler(request: Request, exc: GSEServiceError) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_502_BAD_GATEWAY,
        content={"detail": str(exc), "error": "gse_service_error"},
    )


# Routers
app.include_router(company_router, prefix="/api/v1")
app.include_router(evidence_router, prefix="/api/v1")
app.include_router(evaluation_router, prefix="/api/v1")
app.include_router(scoring_router, prefix="/api/v1")
app.include_router(gse_router, prefix="/api/v1")


# System Endpoints
@app.get("/health", summary="Health Check", tags=["System"])
def health_check() -> Dict[str, str]:
    """Return health status of the application."""
    return {
        "status": "healthy",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
    }

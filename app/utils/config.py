"""Application configuration using Pydantic Settings."""

from functools import lru_cache
import json
import os
from typing import Annotated, Any, Optional
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Vercel sets this in its builds and functions. It replaces X-Forwarded-For with the real visitor address, so
# exactly one entry can be trusted there.
ON_VERCEL = os.environ.get("VERCEL") == "1"

# The public website. On Vercel it is the only site allowed to call the API unless CORS_ALLOW_ORIGINS is set.
WEBSITE_URL = "https://substantia-seven.vercel.app"


class Settings(BaseSettings):
    """Application configuration settings for Substantia."""

    # Application settings
    APP_NAME: str = "Substantia"
    APP_ENV: str = "production" if ON_VERCEL else "development"  # set to "production" on a public host
    DEBUG: bool = False
    API_PREFIX: str = "/api"

    # Public API protection (see app/utils/http_security.py)
    ALLOWED_HOSTS: Annotated[list[str], NoDecode] = ["*"]
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_PER_MINUTE: int = 120
    ANALYSIS_RATE_LIMIT_PER_MINUTE: int = 20
    MAX_CONCURRENT_ANALYSES: int = 2
    # Number of trusted reverse proxies in front of the API. 0 ignores X-Forwarded-For, which callers can forge.
    TRUSTED_PROXY_HOPS: int = 1 if ON_VERCEL else 0

    # SEC EDGAR Integration. The SEC asks automated clients to identify themselves with contact details:
    # set SEC_USER_AGENT="Your Name your.email@example.com" in .env. Never commit personal details here.
    SEC_USER_AGENT: str = "Substantia (contact not configured)"
    SEC_REQUEST_TIMEOUT: float = 30.0
    SEC_BASE_URL: str = "https://data.sec.gov"
    SEC_FILES_BASE_URL: str = "https://www.sec.gov/files"
    SEC_ARCHIVES_BASE_URL: str = "https://www.sec.gov/Archives/edgar/data"

    # Document Ingestion & Passage Retrieval Configuration
    DOCUMENT_CACHE_IN_MEMORY: bool = True
    DOCUMENT_PERSIST_RAW: bool = False
    DEFAULT_ESG_KEYWORDS: list[str] = [
        # Environmental
        "emissions", "greenhouse gas", "ghg", "carbon", "climate", "renewable energy",
        "energy", "water", "waste", "recycling", "sustainability", "net zero",
        "decarbonization", "environmental",
        # Social
        "employees", "workforce", "diversity", "inclusion", "health and safety",
        "human rights", "community",
        # Governance
        "board", "governance", "ethics", "compliance", "risk management",
    ]

    # Claim evaluation: deterministic rule-based engine only (no paid AI provider is used)
    EVALUATION_CACHE_IN_MEMORY: bool = True

    # Scoring Engine Configuration (rationale documented in docs/ESG_INTEGRITY_SCORE_METHODOLOGY.md)
    SCORE_WEIGHT_ENVIRONMENTAL: float = 0.40
    SCORE_WEIGHT_SOCIAL: float = 0.35
    SCORE_WEIGHT_GOVERNANCE: float = 0.25
    SCORING_METHODOLOGY_VERSION: str = "1.5.0"
    # Minimum assessable (non-insufficient-evidence, E/S/G-mapped) claims before an overall score is produced
    SCORE_MIN_ASSESSABLE_CLAIMS: int = 3
    # Below this share (percent) of claims with any relevant evidence, no overall score is produced: a high number
    # resting on a minority of the claims would mislead
    SCORE_MIN_EVIDENCE_COVERAGE: float = 50.0
    # Low-materiality claims (weight below threshold) may hold at most this share of a pillar's weight
    SCORE_LOW_MATERIALITY_THRESHOLD: float = 1.0
    SCORE_LOW_MATERIALITY_MAX_SHARE: float = 0.25
    # Confidence is capped at MEDIUM when every evaluation is rule-based (keyword heuristics, not reading comprehension)
    SCORE_CAP_CONFIDENCE_FOR_RULE_BASED: bool = True

    # CORS Configuration (for local and deployed frontend clients)
    # Accepts a JSON list or a comma-separated string.
    CORS_ALLOW_ORIGINS: Annotated[list[str], NoDecode] = [WEBSITE_URL] if ON_VERCEL else [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Future Database Integration
    DATABASE_URL: Optional[str] = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("CORS_ALLOW_ORIGINS", "ALLOWED_HOSTS", mode="before")
    @classmethod
    def _parse_list(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        text = value.strip()
        if text.startswith("["):
            return json.loads(text)
        return [item.strip().rstrip("/") for item in text.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.strip().lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached instance of application settings."""
    return Settings()


settings = get_settings()

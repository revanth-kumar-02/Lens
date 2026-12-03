"""Pydantic schemas for HackLens AI modular search infrastructure."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from urllib.parse import urlparse, urlunparse

from pydantic import BaseModel, Field, field_validator


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def canonicalize_url(url: str) -> str:
    """Normalize URL for canonical deduplication (strip fragments, trailing slashes, lower host)."""
    raw = url.strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"
    # Drop tracking query params if needed, keep core query
    return urlunparse((scheme, netloc, path, "", parsed.query, ""))


class ProviderName(str, Enum):
    DUCKDUCKGO = "duckduckgo"
    TAVILY = "tavily"


class SearchErrorType(str, Enum):
    SEARCH_TIMEOUT = "SEARCH_TIMEOUT"
    SEARCH_RATE_LIMITED = "SEARCH_RATE_LIMITED"
    SEARCH_AUTH_FAILURE = "SEARCH_AUTH_FAILURE"
    SEARCH_QUOTA_EXHAUSTED = "SEARCH_QUOTA_EXHAUSTED"
    SEARCH_NETWORK_FAILURE = "SEARCH_NETWORK_FAILURE"
    SEARCH_INVALID_REQUEST = "SEARCH_INVALID_REQUEST"
    SEARCH_PROVIDER_UNAVAILABLE = "SEARCH_PROVIDER_UNAVAILABLE"
    SEARCH_EMPTY_RESULTS = "SEARCH_EMPTY_RESULTS"


class ProviderErrorInfo(BaseModel):
    """Structured, safe error diagnostic (never contains secrets or stack traces)."""

    provider: ProviderName
    error_type: SearchErrorType
    retryable: bool = False
    attempts: int = 1
    elapsed_time: float = 0.0
    safe_error_message: str = ""


class SearchVerificationStatus(str, Enum):
    UNVERIFIED_CANDIDATE = "unverified_candidate"
    OFFICIAL_SOURCE_CANDIDATE = "official_source_candidate"
    SECONDARY_REFERENCE = "secondary_reference"


class SearchRequest(BaseModel):
    """Normalized search request generated from HackLens theme intelligence or agent tasks."""

    query: str = Field(min_length=1)
    max_results: int = Field(default=8, ge=1, le=50)
    include_domains: list[str] = Field(default_factory=list)
    region: str = "in-en"
    language: str = "en"
    domain_keywords: list[str] = Field(default_factory=list)
    require_deep_research: bool = False
    min_acceptable_results: int = Field(default=3, ge=1, le=20)
    min_relevance_threshold: float = Field(default=0.25, ge=0.0, le=1.0)
    expected_source_categories: list[str] = Field(default_factory=list)
    timeout_sec: float = Field(default=15.0, ge=1.0, le=60.0)


class SearchCandidate(BaseModel):
    """Validated search result candidate with full provenance. Never fabricated."""

    title: str
    url: str
    canonical_url: str = ""
    snippet: str = ""
    provider: ProviderName
    publication_date: str | None = None
    retrieved_at: str = Field(default_factory=utc_now_iso)
    discovering_query: str = ""
    verification_status: SearchVerificationStatus = SearchVerificationStatus.UNVERIFIED_CANDIDATE
    relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)

    @field_validator("url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError(f"Invalid search result URL: {v}")
        return cleaned

    def model_post_init(self, __context: object) -> None:
        if not self.canonical_url:
            self.canonical_url = canonicalize_url(self.url)


class ProviderStatus(BaseModel):
    """Health, latency, and error status for a single provider execution."""

    provider: ProviderName
    available: bool = True
    succeeded: bool = False
    timed_out: bool = False
    rate_limited: bool = False
    result_count: int = 0
    latency_ms: float = 0.0
    attempts: int = 1
    circuit_state: str = "CLOSED"
    error_type: SearchErrorType | None = None
    error_info: ProviderErrorInfo | None = None
    error_message: str | None = None


class OrchestratedSearchResponse(BaseModel):
    """Unified output from SearchOrchestrator across providers."""

    query: str
    query_id: str = ""
    candidates: list[SearchCandidate] = Field(default_factory=list)
    providers_used: list[ProviderName] = Field(default_factory=list)
    tavily_invoked: bool = False
    tavily_trigger_reasons: list[str] = Field(default_factory=list)
    provider_statuses: list[ProviderStatus] = Field(default_factory=list)
    deduplicated_removed_count: int = 0
    average_relevance: float = 0.0
    cache_hit: bool = False
    all_providers_failed: bool = False

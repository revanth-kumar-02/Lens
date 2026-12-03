"""Modular search provider infrastructure for HackLens AI."""

from hacklens.search.base import (
    BaseSearchProvider,
    SearchProviderError,
    SearchRateLimitError,
    SearchTimeoutError,
)
from hacklens.search.circuit_breaker import CircuitState, ProviderCircuitBreaker
from hacklens.search.duckduckgo_provider import DuckDuckGoProvider
from hacklens.search.schemas import (
    OrchestratedSearchResponse,
    ProviderErrorInfo,
    ProviderName,
    ProviderStatus,
    SearchCandidate,
    SearchErrorType,
    SearchRequest,
    SearchVerificationStatus,
    canonicalize_url,
)
from hacklens.search.search_orchestrator import SearchOrchestrator
from hacklens.search.tavily_provider import TavilyProvider

__all__ = [
    "BaseSearchProvider",
    "CircuitState",
    "DuckDuckGoProvider",
    "OrchestratedSearchResponse",
    "ProviderCircuitBreaker",
    "ProviderErrorInfo",
    "ProviderName",
    "ProviderStatus",
    "SearchCandidate",
    "SearchErrorType",
    "SearchOrchestrator",
    "SearchProviderError",
    "SearchRateLimitError",
    "SearchRequest",
    "SearchTimeoutError",
    "SearchVerificationStatus",
    "TavilyProvider",
    "canonicalize_url",
]

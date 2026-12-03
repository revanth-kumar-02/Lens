"""Abstract base class for HackLens AI search providers."""

from __future__ import annotations

from abc import ABC, abstractmethod

from hacklens.search.schemas import ProviderName, ProviderStatus, SearchCandidate, SearchRequest


class SearchProviderError(RuntimeError):
    """Base error raised by a search provider."""


class SearchTimeoutError(SearchProviderError):
    """Raised when a search provider exceeds its request timeout."""


class SearchRateLimitError(SearchProviderError):
    """Raised when a search provider returns a rate-limit response."""


class BaseSearchProvider(ABC):
    """Consistent asynchronous interface for all search providers."""

    provider_name: ProviderName

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if the provider is configured and ready."""

    @abstractmethod
    async def search(
        self, request: SearchRequest
    ) -> tuple[list[SearchCandidate], ProviderStatus]:
        """Execute an asynchronous search and return validated candidates + status."""

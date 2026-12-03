"""Search providers (Tavily primary + DuckDuckGo fallback) with budget enforcement."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from ddgs import DDGS
from tavily import TavilyClient
from tenacity import retry, stop_after_attempt, wait_exponential

from hacklens.config import ExecutionBudget, Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    published_date: str | None = None
    provider: str = "tavily"


class SearchBudgetExhaustedError(RuntimeError):
    """Raised when search budget is exhausted."""


class SearchService:
    """Thread-safe search service supporting Tavily and DuckDuckGo fallback."""

    def __init__(
        self,
        settings: Settings | None = None,
        budget: ExecutionBudget | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.budget = budget or ExecutionBudget()
        self._lock = threading.Lock()
        self.search_calls = 0

    def _reserve_search(self) -> None:
        with self._lock:
            if self.search_calls >= self.budget.search_budget:
                raise SearchBudgetExhaustedError(
                    f"Search budget ({self.budget.search_budget}) exhausted."
                )
            self.search_calls += 1

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        reraise=True,
    )
    def search(
        self,
        query: str,
        max_results: int = 8,
        include_domains: list[str] | None = None,
    ) -> list[SearchResult]:
        """Execute a web search using Tavily if configured, otherwise DuckDuckGo."""
        self._reserve_search()
        if self.settings.has_tavily:
            try:
                client = TavilyClient(api_key=self.settings.tavily_api_key)
                kwargs: dict = {
                    "query": query,
                    "max_results": max_results,
                    "search_depth": "advanced",
                }
                if include_domains:
                    kwargs["include_domains"] = include_domains
                resp = client.search(**kwargs)
                results: list[SearchResult] = []
                for item in resp.get("results", []):
                    results.append(
                        SearchResult(
                            title=str(item.get("title", "")).strip(),
                            url=str(item.get("url", "")).strip(),
                            snippet=str(item.get("content", "")).strip(),
                            published_date=item.get("published_date"),
                            provider="tavily",
                        )
                    )
                return results
            except Exception as exc:
                logger.warning("Tavily search failed, falling back to DuckDuckGo: %s", exc)

        # Fallback: DuckDuckGo Search
        results = []
        try:
            with DDGS() as ddgs:
                for item in ddgs.text(query, max_results=max_results):
                    results.append(
                        SearchResult(
                            title=str(item.get("title", "")).strip(),
                            url=str(item.get("href", "")).strip(),
                            snippet=str(item.get("body", "")).strip(),
                            published_date=None,
                            provider="ddgs",
                        )
                    )
        except Exception as exc:
            logger.warning("DuckDuckGo search failed for query '%s': %s", query, exc)
        return results

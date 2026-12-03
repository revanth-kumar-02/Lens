"""SearchService facade bridging SearchOrchestrator to ToolRegistry and LangGraph nodes."""

from __future__ import annotations

import asyncio
import concurrent.futures
import logging
from dataclasses import dataclass

from hacklens.config import ExecutionBudget, Settings, get_settings
from hacklens.search.schemas import OrchestratedSearchResponse, SearchRequest
from hacklens.search.search_orchestrator import SearchOrchestrator

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    published_date: str | None = None
    provider: str = "duckduckgo"


class SearchBudgetExhaustedError(RuntimeError):
    """Raised when search budget is exhausted."""


def _run_coro(coro):
    """Run an async coroutine safely whether or not an event loop is already running."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


class SearchService:
    """Adapter exposing SearchOrchestrator (DuckDuckGo default + conditional Tavily)."""

    def __init__(
        self,
        settings: Settings | None = None,
        budget: ExecutionBudget | None = None,
        orchestrator: SearchOrchestrator | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.budget = budget or ExecutionBudget()
        self.orchestrator = orchestrator or SearchOrchestrator(
            settings=self.settings, budget=self.budget
        )

    @property
    def search_calls(self) -> int:
        return self.orchestrator.search_calls

    def _reserve_search(self) -> None:
        if not self.orchestrator._reserve_budget():
            raise SearchBudgetExhaustedError(
                f"Search budget ({self.budget.search_budget}) exhausted."
            )

    def search_orchestrated(self, request: SearchRequest) -> OrchestratedSearchResponse:
        """Execute a full orchestrated search and return provenance + provider statuses."""
        if self.orchestrator.search_calls >= self.budget.search_budget:
            raise SearchBudgetExhaustedError(
                f"Search budget ({self.budget.search_budget}) exhausted."
            )
        return _run_coro(self.orchestrator.search(request))

    def search(
        self,
        query: str,
        max_results: int = 8,
        include_domains: list[str] | None = None,
        domain_keywords: list[str] | None = None,
        require_deep_research: bool = False,
    ) -> list[SearchResult]:
        """Execute search via SearchOrchestrator and return normalized SearchResult list."""
        req = SearchRequest(
            query=query,
            max_results=max_results,
            include_domains=include_domains or [],
            domain_keywords=domain_keywords or [],
            require_deep_research=require_deep_research,
        )
        resp = self.search_orchestrated(req)
        return [
            SearchResult(
                title=c.title,
                url=c.url,
                snippet=c.snippet,
                published_date=c.publication_date,
                provider=c.provider.value,
            )
            for c in resp.candidates
        ]

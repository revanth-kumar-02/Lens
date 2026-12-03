"""Central Search Orchestrator: DuckDuckGo default + conditional Tavily fallback."""

from __future__ import annotations

import asyncio
import logging
import re
import threading
from typing import Sequence

from hacklens.config import ExecutionBudget, Settings, get_settings
from hacklens.search.base import BaseSearchProvider
from hacklens.search.duckduckgo_provider import DuckDuckGoProvider
from hacklens.search.schemas import (
    OrchestratedSearchResponse,
    ProviderName,
    ProviderStatus,
    SearchCandidate,
    SearchRequest,
    SearchVerificationStatus,
)
from hacklens.search.tavily_provider import TavilyProvider

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


def _tokenize(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(text.lower()))


def _title_similarity(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


class SearchOrchestrator:
    """Coordinates DuckDuckGo (default) and conditional Tavily search with budget & deduplication."""

    def __init__(
        self,
        settings: Settings | None = None,
        budget: ExecutionBudget | None = None,
        ddg_provider: BaseSearchProvider | None = None,
        tavily_provider: BaseSearchProvider | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.budget = budget or ExecutionBudget()
        self.ddg: BaseSearchProvider = ddg_provider or DuckDuckGoProvider()
        self.tavily: BaseSearchProvider = tavily_provider or TavilyProvider(
            api_key=self.settings.tavily_api_key
        )
        self._lock = threading.Lock()
        self.search_calls = 0

    def _reserve_budget(self) -> bool:
        with self._lock:
            if self.search_calls >= self.budget.search_budget:
                return False
            self.search_calls += 1
            return True

    @staticmethod
    def _score_candidate_relevance(
        candidate: SearchCandidate, request: SearchRequest
    ) -> float:
        text = f"{candidate.title} {candidate.snippet}".lower()
        target_terms = _tokenize(request.query) | {
            k.lower() for k in request.domain_keywords if k.strip()
        }
        if not target_terms:
            return 0.5
        hits = sum(1 for t in target_terms if t in text)
        base = hits / max(1, min(len(target_terms), 6))
        if candidate.verification_status == SearchVerificationStatus.OFFICIAL_SOURCE_CANDIDATE:
            base = min(1.0, base + 0.1)
        return round(min(1.0, base), 3)

    def _evaluate_tavily_need(
        self,
        request: SearchRequest,
        ddg_candidates: list[SearchCandidate],
        ddg_status: ProviderStatus,
    ) -> list[str]:
        reasons: list[str] = []
        if not ddg_status.succeeded:
            reasons.append("DuckDuckGo failed or timed out")

        relevant = [
            c for c in ddg_candidates if c.relevance_score >= request.min_relevance_threshold
        ]
        if len(relevant) < request.min_acceptable_results:
            reasons.append(
                f"Too few relevant DuckDuckGo results ({len(relevant)} < {request.min_acceptable_results})"
            )

        avg_rel = (
            sum(c.relevance_score for c in ddg_candidates) / len(ddg_candidates)
            if ddg_candidates
            else 0.0
        )
        if ddg_candidates and avg_rel < request.min_relevance_threshold:
            reasons.append(
                f"Low average relevance ({avg_rel:.2f} < {request.min_relevance_threshold:.2f})"
            )

        if request.expected_source_categories:
            from hacklens.tools.source_registry import classify_source_type

            found_types = {classify_source_type(c.url).value for c in ddg_candidates}
            missing = [
                cat for cat in request.expected_source_categories if cat not in found_types
            ]
            if missing:
                reasons.append(f"Missing expected source categories: {', '.join(missing)}")

        if request.require_deep_research:
            reasons.append("Explicit deep research requested")

        return reasons

    @staticmethod
    def _deduplicate(
        candidates: Sequence[SearchCandidate],
        similarity_threshold: float = 0.85,
    ) -> tuple[list[SearchCandidate], int]:
        by_url: dict[str, SearchCandidate] = {}
        removed = 0

        for cand in candidates:
            existing = by_url.get(cand.canonical_url)
            if existing is None:
                by_url[cand.canonical_url] = cand
            else:
                removed += 1
                # Prefer official source candidate or higher relevance
                if (
                    cand.verification_status == SearchVerificationStatus.OFFICIAL_SOURCE_CANDIDATE
                    and existing.verification_status != SearchVerificationStatus.OFFICIAL_SOURCE_CANDIDATE
                ) or cand.relevance_score > existing.relevance_score:
                    by_url[cand.canonical_url] = cand

        unique_list: list[SearchCandidate] = []
        for cand in by_url.values():
            is_dup = False
            for idx, kept in enumerate(unique_list):
                if _title_similarity(cand.title, kept.title) >= similarity_threshold:
                    is_dup = True
                    removed += 1
                    if cand.relevance_score > kept.relevance_score:
                        unique_list[idx] = cand
                    break
            if not is_dup:
                unique_list.append(cand)

        unique_list.sort(key=lambda c: c.relevance_score, reverse=True)
        return unique_list, removed

    async def search(self, request: SearchRequest) -> OrchestratedSearchResponse:
        """Execute DuckDuckGo first, conditionally invoke Tavily, merge, and deduplicate."""
        if not self._reserve_budget():
            return OrchestratedSearchResponse(
                query=request.query,
                provider_statuses=[
                    ProviderStatus(
                        provider=ProviderName.DUCKDUCKGO,
                        available=True,
                        succeeded=False,
                        error_message=f"Search budget ({self.budget.search_budget}) exhausted.",
                    )
                ],
            )

        # 1. Default provider: DuckDuckGo
        ddg_candidates, ddg_status = await self.ddg.search(request)
        for c in ddg_candidates:
            c.relevance_score = self._score_candidate_relevance(c, request)

        statuses = [ddg_status]
        providers_used = [ProviderName.DUCKDUCKGO]
        all_candidates = list(ddg_candidates)

        # 2. Evaluate whether Tavily is needed
        tavily_reasons = self._evaluate_tavily_need(request, ddg_candidates, ddg_status)
        tavily_invoked = False

        if tavily_reasons:
            if not self.tavily.is_available():
                statuses.append(
                    ProviderStatus(
                        provider=ProviderName.TAVILY,
                        available=False,
                        succeeded=False,
                        error_message="Tavily needed but TAVILY_API_KEY is not configured.",
                    )
                )
            elif self._reserve_budget():
                tavily_invoked = True
                providers_used.append(ProviderName.TAVILY)
                tav_candidates, tav_status = await self.tavily.search(request)
                for c in tav_candidates:
                    c.relevance_score = self._score_candidate_relevance(c, request)
                statuses.append(tav_status)
                if tav_status.succeeded:
                    all_candidates.extend(tav_candidates)

        deduped, removed_count = self._deduplicate(all_candidates)
        deduped = deduped[: request.max_results]
        avg_rel = (
            round(sum(c.relevance_score for c in deduped) / len(deduped), 3)
            if deduped
            else 0.0
        )

        return OrchestratedSearchResponse(
            query=request.query,
            candidates=deduped,
            providers_used=providers_used,
            tavily_invoked=tavily_invoked,
            tavily_trigger_reasons=tavily_reasons,
            provider_statuses=statuses,
            deduplicated_removed_count=removed_count,
            average_relevance=avg_rel,
        )

    async def search_batch(
        self,
        requests: list[SearchRequest],
        max_concurrency: int = 4,
    ) -> list[OrchestratedSearchResponse]:
        """Execute multiple domain-specific search requests concurrently within limits."""
        sem = asyncio.Semaphore(max(1, max_concurrency))

        async def _run_one(req: SearchRequest) -> OrchestratedSearchResponse:
            async with sem:
                return await self.search(req)

        return await asyncio.gather(*(_run_one(r) for r in requests))

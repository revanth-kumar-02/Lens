"""Central Search Orchestrator: circuit breakers, caching, in-flight dedup, and fallback."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import threading
from typing import Any, Sequence

from hacklens.config import ExecutionBudget, Settings, get_settings
from hacklens.search.base import BaseSearchProvider
from hacklens.search.circuit_breaker import CircuitState, ProviderCircuitBreaker
from hacklens.search.duckduckgo_provider import DuckDuckGoProvider
from hacklens.search.schemas import (
    OrchestratedSearchResponse,
    ProviderName,
    ProviderStatus,
    SearchCandidate,
    SearchErrorType,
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
    """Provider-independent orchestrator with circuit breakers, global limits, caching, and observability."""

    def __init__(
        self,
        settings: Settings | None = None,
        budget: ExecutionBudget | None = None,
        ddg_provider: BaseSearchProvider | None = None,
        tavily_provider: BaseSearchProvider | None = None,
        prefer_tavily_first: bool = False,
        circuit_failure_threshold: int = 3,
        circuit_cooldown_sec: float = 60.0,
        max_provider_concurrency: int = 3,
    ) -> None:
        self.settings = settings or get_settings()
        self.budget = budget or ExecutionBudget()
        self.ddg: BaseSearchProvider = ddg_provider or DuckDuckGoProvider()
        self.tavily: BaseSearchProvider = tavily_provider or TavilyProvider(
            api_key=self.settings.tavily_api_key
        )
        self.prefer_tavily_first = prefer_tavily_first
        self._lock = threading.Lock()
        self.search_calls = 0

        # Global concurrency semaphores (shared across all workers)
        self._provider_semaphores: dict[ProviderName, threading.Semaphore] = {
            ProviderName.TAVILY: threading.Semaphore(max(1, max_provider_concurrency)),
            ProviderName.DUCKDUCKGO: threading.Semaphore(min(2, max(1, max_provider_concurrency))),
        }

        # Circuit breakers
        self.circuit_breakers: dict[ProviderName, ProviderCircuitBreaker] = {
            ProviderName.TAVILY: ProviderCircuitBreaker(
                "tavily", failure_threshold=circuit_failure_threshold, cooldown_sec=circuit_cooldown_sec
            ),
            ProviderName.DUCKDUCKGO: ProviderCircuitBreaker(
                "duckduckgo", failure_threshold=circuit_failure_threshold, cooldown_sec=circuit_cooldown_sec
            ),
        }

        # Query result cache & in-flight deduplication
        self._cache: dict[str, OrchestratedSearchResponse] = {}
        self._inflight: dict[str, asyncio.Future] = {}

        # Observability metrics
        self._metrics: dict[str, Any] = {
            "total_requests": 0,
            "cache_hits": 0,
            "fallbacks_triggered": 0,
            "providers": {
                ProviderName.TAVILY.value: {"requests": 0, "successes": 0, "timeouts": 0, "retries": 0, "latency_ms_sum": 0.0},
                ProviderName.DUCKDUCKGO.value: {"requests": 0, "successes": 0, "timeouts": 0, "retries": 0, "latency_ms_sum": 0.0},
            },
        }

    @staticmethod
    def _fingerprint(request: SearchRequest) -> str:
        norm = f"{request.query.strip().lower()}|{','.join(sorted(request.include_domains))}|{request.max_results}"
        return hashlib.sha1(norm.encode("utf-8")).hexdigest()[:12]

    def _reserve_budget(self) -> bool:
        with self._lock:
            if self.search_calls >= self.budget.search_budget:
                return False
            self.search_calls += 1
            return True

    def _record_provider_metric(self, status: ProviderStatus) -> None:
        with self._lock:
            pm = self._metrics["providers"][status.provider.value]
            pm["requests"] += 1
            if status.succeeded:
                pm["successes"] += 1
            if status.timed_out:
                pm["timeouts"] += 1
            pm["retries"] += max(0, status.attempts - 1)
            pm["latency_ms_sum"] += status.latency_ms

    def get_metrics_summary(self) -> dict[str, Any]:
        with self._lock:
            total = max(1, self._metrics["total_requests"])
            summary: dict[str, Any] = {
                "total_requests": self._metrics["total_requests"],
                "cache_hit_rate": round(self._metrics["cache_hits"] / total, 3),
                "fallback_count": self._metrics["fallbacks_triggered"],
                "providers": {},
            }
            for pname, pm in self._metrics["providers"].items():
                reqs = pm["requests"]
                cb = self.circuit_breakers[ProviderName(pname)]
                summary["providers"][pname] = {
                    "requests": reqs,
                    "success_rate": round(pm["successes"] / reqs, 3) if reqs else 0.0,
                    "timeout_rate": round(pm["timeouts"] / reqs, 3) if reqs else 0.0,
                    "avg_latency_ms": round(pm["latency_ms_sum"] / reqs, 1) if reqs else 0.0,
                    "retry_count": pm["retries"],
                    "circuit_state": cb.state.value,
                    "available": cb.allow_request(),
                }
            return summary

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

    async def _call_provider(
        self,
        provider: BaseSearchProvider,
        request: SearchRequest,
        query_id: str,
    ) -> tuple[list[SearchCandidate], ProviderStatus]:
        pname = provider.provider_name
        cb = self.circuit_breakers[pname]
        if not provider.is_available():
            return [], ProviderStatus(
                provider=pname,
                available=False,
                succeeded=False,
                circuit_state=cb.state.value,
                error_type=SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE,
                error_message=f"{pname.value} not configured.",
            )
        if not cb.allow_request():
            logger.info("provider=%s query_id=%s status=circuit_open", pname.value, query_id)
            return [], ProviderStatus(
                provider=pname,
                available=False,
                succeeded=False,
                circuit_state=CircuitState.OPEN.value,
                error_type=SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE,
                error_message=f"{pname.value} circuit breaker is OPEN.",
            )

        sem = self._provider_semaphores[pname]
        await asyncio.to_thread(sem.acquire)
        try:
            cands, status = await provider.search(request)
        finally:
            sem.release()

        if status.succeeded:
            cb.record_success()
            for c in cands:
                c.relevance_score = self._score_candidate_relevance(c, request)
            logger.info(
                "provider=%s query_id=%s status=success latency_ms=%.1f results_count=%d attempt=%d",
                pname.value,
                query_id,
                status.latency_ms,
                len(cands),
                status.attempts,
            )
        else:
            permanent = status.error_type in (
                SearchErrorType.SEARCH_AUTH_FAILURE,
                SearchErrorType.SEARCH_QUOTA_EXHAUSTED,
                SearchErrorType.SEARCH_INVALID_REQUEST,
            )
            cb.record_failure(permanent=permanent)
            logger.warning(
                "provider=%s query_id=%s status=failed error_type=%s attempt=%d latency_ms=%.1f",
                pname.value,
                query_id,
                status.error_type.value if status.error_type else "UNKNOWN",
                status.attempts,
                status.latency_ms,
            )
        status.circuit_state = cb.state.value
        self._record_provider_metric(status)
        return cands, status

    async def search(self, request: SearchRequest) -> OrchestratedSearchResponse:
        """Execute search with caching, in-flight dedup, circuit breakers, and fallback."""
        query_id = self._fingerprint(request)
        with self._lock:
            self._metrics["total_requests"] += 1
            if query_id in self._cache:
                self._metrics["cache_hits"] += 1
                cached = self._cache[query_id].model_copy(deep=True)
                cached.cache_hit = True
                return cached

        # Duplicate in-flight prevention
        if query_id in self._inflight:
            return await self._inflight[query_id]

        loop = asyncio.get_running_loop()
        fut: asyncio.Future = loop.create_future()
        self._inflight[query_id] = fut
        try:
            resp = await self._execute_search(request, query_id)
            if not resp.all_providers_failed:
                with self._lock:
                    self._cache[query_id] = resp.model_copy(deep=True)
            fut.set_result(resp)
            return resp
        except Exception as exc:
            fut.set_exception(exc)
            raise
        finally:
            self._inflight.pop(query_id, None)

    async def _execute_search(
        self, request: SearchRequest, query_id: str
    ) -> OrchestratedSearchResponse:
        if not self._reserve_budget():
            return OrchestratedSearchResponse(
                query=request.query,
                query_id=query_id,
                all_providers_failed=True,
                provider_statuses=[
                    ProviderStatus(
                        provider=ProviderName.TAVILY,
                        available=False,
                        succeeded=False,
                        error_type=SearchErrorType.SEARCH_QUOTA_EXHAUSTED,
                        error_message=f"Search budget ({self.budget.search_budget}) exhausted.",
                    )
                ],
            )

        statuses: list[ProviderStatus] = []
        providers_used: list[ProviderName] = []
        all_candidates: list[SearchCandidate] = []
        tavily_invoked = False
        tavily_reasons: list[str] = []

        use_tavily_first = self.prefer_tavily_first and self.tavily.is_available() and self.circuit_breakers[ProviderName.TAVILY].allow_request()
        primary = self.tavily if use_tavily_first else self.ddg
        secondary = self.ddg if use_tavily_first else self.tavily

        # 1. Primary provider
        p_cands, p_status = await self._call_provider(primary, request, query_id)
        statuses.append(p_status)
        if p_status.available:
            providers_used.append(primary.provider_name)
            if primary.provider_name == ProviderName.TAVILY:
                tavily_invoked = True
        all_candidates.extend(p_cands)

        # 2. Decide whether secondary fallback is needed
        relevant_count = sum(
            1 for c in p_cands if c.relevance_score >= request.min_relevance_threshold
        )
        need_fallback = (
            not p_status.succeeded
            or relevant_count < request.min_acceptable_results
            or request.require_deep_research
        )
        if need_fallback:
            reason = (
                f"{primary.provider_name.value} failed"
                if not p_status.succeeded
                else f"Insufficient relevant results ({relevant_count} < {request.min_acceptable_results})"
            )
            tavily_reasons.append(reason)
            if secondary.is_available() and self.circuit_breakers[secondary.provider_name].allow_request():
                if self._reserve_budget():
                    with self._lock:
                        self._metrics["fallbacks_triggered"] += 1
                    s_cands, s_status = await self._call_provider(secondary, request, query_id)
                    statuses.append(s_status)
                    if s_status.available:
                        providers_used.append(secondary.provider_name)
                        if secondary.provider_name == ProviderName.TAVILY:
                            tavily_invoked = True
                    all_candidates.extend(s_cands)
            else:
                statuses.append(
                    ProviderStatus(
                        provider=secondary.provider_name,
                        available=False,
                        succeeded=False,
                        circuit_state=self.circuit_breakers[secondary.provider_name].state.value,
                        error_type=SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE,
                        error_message=f"{secondary.provider_name.value} unavailable or circuit OPEN.",
                    )
                )

        any_succeeded = any(s.succeeded for s in statuses)
        deduped, removed = self._deduplicate(all_candidates)
        deduped = deduped[: request.max_results]
        avg_rel = round(sum(c.relevance_score for c in deduped) / len(deduped), 3) if deduped else 0.0

        return OrchestratedSearchResponse(
            query=request.query,
            query_id=query_id,
            candidates=deduped,
            providers_used=providers_used,
            tavily_invoked=tavily_invoked,
            tavily_trigger_reasons=tavily_reasons,
            provider_statuses=statuses,
            deduplicated_removed_count=removed,
            average_relevance=avg_rel,
            all_providers_failed=not any_succeeded,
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

"""DuckDuckGo web discovery provider using `ddgs` with global concurrency & error classification."""

from __future__ import annotations

import asyncio
import logging
import random
import threading
import time
from typing import Any

from ddgs import DDGS
from pydantic import ValidationError

from hacklens.search.base import BaseSearchProvider
from hacklens.search.schemas import (
    ProviderErrorInfo,
    ProviderName,
    ProviderStatus,
    SearchCandidate,
    SearchErrorType,
    SearchRequest,
    SearchVerificationStatus,
)

logger = logging.getLogger(__name__)
_GLOBAL_DDG_SEMAPHORE = threading.Semaphore(2)


def classify_ddg_error(exc: Exception) -> tuple[SearchErrorType, bool]:
    """Classify DuckDuckGo / ddgs exceptions into SearchErrorType and retryability."""
    msg = str(exc).lower()
    if "no results found" in msg:
        return SearchErrorType.SEARCH_EMPTY_RESULTS, False
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or "timed out" in msg or "timeout" in msg:
        return SearchErrorType.SEARCH_TIMEOUT, True
    if any(tok in msg for tok in ("ratelimit", "rate limit", "429", "too many requests")):
        return SearchErrorType.SEARCH_RATE_LIMITED, True
    return SearchErrorType.SEARCH_NETWORK_FAILURE, True


class DuckDuckGoProvider(BaseSearchProvider):
    """Web discovery provider backed by `ddgs` with shared global concurrency limits."""

    provider_name = ProviderName.DUCKDUCKGO

    def __init__(self, max_retries: int = 1, backend: str = "duckduckgo") -> None:
        self.max_retries = max_retries
        self.backend = backend

    def is_available(self) -> bool:
        return True

    @staticmethod
    def _build_query(request: SearchRequest) -> str:
        q = request.query.strip()
        if request.include_domains:
            site_filter = " OR ".join(f"site:{d}" for d in request.include_domains[:4])
            if "site:" not in q.lower():
                q = f"{q} ({site_filter})"
        return q

    def _sync_ddgs_search(self, query: str, max_results: int, region: str) -> list[dict[str, Any]]:
        with _GLOBAL_DDG_SEMAPHORE:
            with DDGS(timeout=8) as ddgs:
                return list(
                    ddgs.text(
                        query,
                        region=region,
                        max_results=max_results,
                        backend=self.backend,
                    )
                    or []
                )

    async def search(
        self, request: SearchRequest
    ) -> tuple[list[SearchCandidate], ProviderStatus]:
        effective_query = self._build_query(request)
        t0 = time.perf_counter()
        last_exc: Exception | None = None
        last_err_type = SearchErrorType.SEARCH_NETWORK_FAILURE
        last_retryable = True
        attempts = 0
        attempt_timeout = min(request.timeout_sec, 8.0)

        for attempt in range(self.max_retries + 1):
            attempts = attempt + 1
            try:
                raw_items = await asyncio.wait_for(
                    asyncio.to_thread(
                        self._sync_ddgs_search,
                        effective_query,
                        request.max_results,
                        request.region,
                    ),
                    timeout=attempt_timeout,
                )
                from hacklens.tools.source_registry import classify_source_provenance

                candidates: list[SearchCandidate] = []
                for item in raw_items:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("href") or item.get("url") or "").strip()
                    title = str(item.get("title") or "").strip()
                    snippet = str(item.get("body") or item.get("snippet") or "").strip()
                    if not url or not title:
                        continue
                    is_official, _ = classify_source_provenance(url)
                    ver_status = (
                        SearchVerificationStatus.OFFICIAL_SOURCE_CANDIDATE
                        if is_official
                        else SearchVerificationStatus.SECONDARY_REFERENCE
                    )
                    try:
                        candidates.append(
                            SearchCandidate(
                                title=title,
                                url=url,
                                snippet=snippet,
                                provider=self.provider_name,
                                publication_date=item.get("published_date") or None,
                                discovering_query=effective_query,
                                verification_status=ver_status,
                            )
                        )
                    except ValidationError as exc:
                        logger.debug("Skipping invalid DuckDuckGo item (%s): %s", url, exc)

                latency_ms = round((time.perf_counter() - t0) * 1000, 1)
                return candidates, ProviderStatus(
                    provider=self.provider_name,
                    available=True,
                    succeeded=True,
                    result_count=len(candidates),
                    latency_ms=latency_ms,
                    attempts=attempts,
                )
            except Exception as exc:
                err_type, retryable = classify_ddg_error(exc)
                if err_type == SearchErrorType.SEARCH_EMPTY_RESULTS:
                    latency_ms = round((time.perf_counter() - t0) * 1000, 1)
                    return [], ProviderStatus(
                        provider=self.provider_name,
                        available=True,
                        succeeded=True,
                        result_count=0,
                        latency_ms=latency_ms,
                        attempts=attempts,
                        error_type=SearchErrorType.SEARCH_EMPTY_RESULTS,
                    )
                last_exc = exc
                last_err_type = err_type
                last_retryable = retryable
                logger.warning(
                    "provider=duckduckgo status=error error_type=%s retryable=%s attempt=%d/%d",
                    err_type.value,
                    retryable,
                    attempts,
                    self.max_retries + 1,
                )
                if not retryable or attempt >= self.max_retries:
                    break
                await asyncio.sleep(0.35 * (2**attempt) + random.uniform(0.0, 0.2))

        elapsed = round(time.perf_counter() - t0, 3)
        safe_msg = f"{last_err_type.value}: {type(last_exc).__name__ if last_exc else 'Error'}"
        err_info = ProviderErrorInfo(
            provider=self.provider_name,
            error_type=last_err_type,
            retryable=last_retryable,
            attempts=attempts,
            elapsed_time=elapsed,
            safe_error_message=safe_msg,
        )
        return [], ProviderStatus(
            provider=self.provider_name,
            available=True,
            succeeded=False,
            timed_out=(last_err_type == SearchErrorType.SEARCH_TIMEOUT),
            rate_limited=(last_err_type == SearchErrorType.SEARCH_RATE_LIMITED),
            result_count=0,
            latency_ms=round(elapsed * 1000, 1),
            attempts=attempts,
            error_type=last_err_type,
            error_info=err_info,
            error_message=safe_msg,
        )

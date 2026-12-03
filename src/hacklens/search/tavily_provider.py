"""Tavily search provider with precise error classification and jittered backoff."""

from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any

from pydantic import ValidationError
from tavily import TavilyClient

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


def classify_tavily_error(exc: Exception) -> tuple[SearchErrorType, bool]:
    """Classify Tavily exceptions into structured SearchErrorType and retryability."""
    msg = str(exc).lower()
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError)) or "timed out" in msg or "timeout" in msg:
        return SearchErrorType.SEARCH_TIMEOUT, True
    if any(k in msg for k in ("401", "unauthorized", "invalid api key", "forbidden", "403")):
        return SearchErrorType.SEARCH_AUTH_FAILURE, False
    if any(k in msg for k in ("quota", "credit", "plan limit", "exceeded your")):
        return SearchErrorType.SEARCH_QUOTA_EXHAUSTED, False
    if any(k in msg for k in ("429", "rate limit", "too many requests")):
        return SearchErrorType.SEARCH_RATE_LIMITED, True
    if any(k in msg for k in ("400", "422", "bad request", "invalid")):
        return SearchErrorType.SEARCH_INVALID_REQUEST, False
    if any(k in msg for k in ("500", "502", "503", "504", "server error")):
        return SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE, True
    return SearchErrorType.SEARCH_NETWORK_FAILURE, True


class TavilyProvider(BaseSearchProvider):
    """Tavily REST API search provider with bounded retries and error classification."""

    provider_name = ProviderName.TAVILY

    def __init__(self, api_key: str = "", max_retries: int = 2) -> None:
        self.api_key = api_key.strip()
        self.max_retries = max_retries

    def is_available(self) -> bool:
        return bool(self.api_key)

    def _sync_tavily_search(self, request: SearchRequest) -> dict[str, Any]:
        client = TavilyClient(api_key=self.api_key)
        kwargs: dict[str, Any] = {
            "query": request.query,
            "max_results": request.max_results,
            "search_depth": "advanced" if request.require_deep_research else "basic",
            "timeout": request.timeout_sec,
        }
        if request.include_domains:
            kwargs["include_domains"] = request.include_domains
        resp = client.search(**kwargs)
        if not isinstance(resp, dict):
            raise ValueError(f"Invalid Tavily response type: {type(resp).__name__}")
        return resp

    async def search(
        self, request: SearchRequest
    ) -> tuple[list[SearchCandidate], ProviderStatus]:
        if not self.is_available():
            err = ProviderErrorInfo(
                provider=self.provider_name,
                error_type=SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE,
                retryable=False,
                attempts=0,
                safe_error_message="TAVILY_API_KEY is not configured.",
            )
            return [], ProviderStatus(
                provider=self.provider_name,
                available=False,
                succeeded=False,
                attempts=0,
                error_type=err.error_type,
                error_info=err,
                error_message=err.safe_error_message,
            )

        t0 = time.perf_counter()
        last_exc: Exception | None = None
        last_err_type = SearchErrorType.SEARCH_NETWORK_FAILURE
        last_retryable = True
        attempts = 0

        for attempt in range(self.max_retries + 1):
            attempts = attempt + 1
            try:
                resp = await asyncio.wait_for(
                    asyncio.to_thread(self._sync_tavily_search, request),
                    timeout=request.timeout_sec + 2.0,
                )
                raw_results = resp.get("results")
                if not isinstance(raw_results, list):
                    raise ValueError("Invalid Tavily response: 400 malformed results list.")

                from hacklens.tools.source_registry import classify_source_provenance

                candidates: list[SearchCandidate] = []
                for item in raw_results:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("url") or "").strip()
                    title = str(item.get("title") or "").strip()
                    snippet = str(item.get("content") or item.get("snippet") or "").strip()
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
                                discovering_query=request.query,
                                verification_status=ver_status,
                            )
                        )
                    except ValidationError as exc:
                        logger.debug("Skipping invalid Tavily item (%s): %s", url, exc)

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
                last_exc = exc
                last_err_type, last_retryable = classify_tavily_error(exc)
                logger.warning(
                    "provider=tavily status=error error_type=%s retryable=%s attempt=%d/%d",
                    last_err_type.value,
                    last_retryable,
                    attempts,
                    self.max_retries + 1,
                )
                if not last_retryable or attempt >= self.max_retries:
                    break
                await asyncio.sleep(0.4 * (2**attempt) + random.uniform(0.0, 0.25))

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

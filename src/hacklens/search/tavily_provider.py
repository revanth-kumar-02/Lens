"""Tavily secondary search provider, invoked conditionally by SearchOrchestrator."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from pydantic import ValidationError
from tavily import TavilyClient

from hacklens.search.base import BaseSearchProvider
from hacklens.search.schemas import (
    ProviderName,
    ProviderStatus,
    SearchCandidate,
    SearchRequest,
    SearchVerificationStatus,
)

logger = logging.getLogger(__name__)


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("ratelimit", "rate limit", "429", "too many requests", "quota"))


class TavilyProvider(BaseSearchProvider):
    """Secondary deep-research search provider backed by Tavily API."""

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
            return [], ProviderStatus(
                provider=self.provider_name,
                available=False,
                succeeded=False,
                error_message="TAVILY_API_KEY is not configured; Tavily disabled.",
            )

        last_exc: Exception | None = None
        rate_limited = False
        timed_out = False

        for attempt in range(self.max_retries + 1):
            try:
                resp = await asyncio.wait_for(
                    asyncio.to_thread(self._sync_tavily_search, request),
                    timeout=request.timeout_sec,
                )
                raw_results = resp.get("results")
                if not isinstance(raw_results, list):
                    raise ValueError("Invalid Tavily response: 'results' must be a list.")

                candidates: list[SearchCandidate] = []
                for item in raw_results:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("url") or "").strip()
                    title = str(item.get("title") or "").strip()
                    snippet = str(item.get("content") or item.get("snippet") or "").strip()
                    if not url or not title:
                        continue
                    from hacklens.tools.source_registry import classify_source_provenance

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

                return candidates, ProviderStatus(
                    provider=self.provider_name,
                    available=True,
                    succeeded=True,
                    result_count=len(candidates),
                )
            except asyncio.TimeoutError:
                timed_out = True
                last_exc = TimeoutError(
                    f"Tavily search timed out after {request.timeout_sec}s"
                )
                logger.warning("Tavily timeout (attempt %d/%d)", attempt + 1, self.max_retries + 1)
            except Exception as exc:
                last_exc = exc
                if _is_rate_limit_error(exc):
                    rate_limited = True
                    logger.warning("Tavily rate-limited (attempt %d/%d): %s", attempt + 1, self.max_retries + 1, exc)
                else:
                    logger.warning("Tavily error (attempt %d/%d): %s", attempt + 1, self.max_retries + 1, exc)

            if attempt < self.max_retries:
                await asyncio.sleep(0.5 * (2**attempt))

        return [], ProviderStatus(
            provider=self.provider_name,
            available=True,
            succeeded=False,
            timed_out=timed_out,
            rate_limited=rate_limited,
            result_count=0,
            error_message=str(last_exc) if last_exc else "Unknown Tavily failure",
        )

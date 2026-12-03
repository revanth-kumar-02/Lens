"""DuckDuckGo web discovery provider using the maintained `ddgs` package."""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any

from ddgs import DDGS
from pydantic import ValidationError

from hacklens.search.base import BaseSearchProvider
from hacklens.search.schemas import (
    ProviderName,
    ProviderStatus,
    SearchCandidate,
    SearchRequest,
    SearchVerificationStatus,
)

logger = logging.getLogger(__name__)
_DDG_SEMAPHORE = threading.Semaphore(2)


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("ratelimit", "rate limit", "429", "too many requests"))


class DuckDuckGoProvider(BaseSearchProvider):
    """Default web discovery provider backed by `ddgs`."""

    provider_name = ProviderName.DUCKDUCKGO

    def __init__(self, max_retries: int = 1) -> None:
        self.max_retries = max_retries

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

    @staticmethod
    def _sync_ddgs_search(query: str, max_results: int, region: str) -> list[dict[str, Any]]:
        with _DDG_SEMAPHORE:
            with DDGS() as ddgs:
                return list(ddgs.text(query, region=region, max_results=max_results) or [])

    async def search(
        self, request: SearchRequest
    ) -> tuple[list[SearchCandidate], ProviderStatus]:
        effective_query = self._build_query(request)
        last_exc: Exception | None = None
        rate_limited = False
        timed_out = False

        attempt_timeout = min(request.timeout_sec, 8.0)
        for attempt in range(self.max_retries + 1):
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
                candidates: list[SearchCandidate] = []
                for item in raw_items:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("href") or item.get("url") or "").strip()
                    title = str(item.get("title") or "").strip()
                    snippet = str(item.get("body") or item.get("snippet") or "").strip()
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
                                discovering_query=effective_query,
                                verification_status=ver_status,
                            )
                        )
                    except ValidationError as exc:
                        logger.debug("Skipping invalid DuckDuckGo item (%s): %s", url, exc)

                return candidates, ProviderStatus(
                    provider=self.provider_name,
                    available=True,
                    succeeded=True,
                    result_count=len(candidates),
                )
            except asyncio.TimeoutError:
                timed_out = True
                last_exc = TimeoutError(
                    f"DuckDuckGo search timed out after {request.timeout_sec}s"
                )
                logger.warning("DuckDuckGo timeout (attempt %d/%d)", attempt + 1, self.max_retries + 1)
            except Exception as exc:
                if "no results found" in str(exc).lower():
                    return [], ProviderStatus(
                        provider=self.provider_name,
                        available=True,
                        succeeded=True,
                        result_count=0,
                    )
                last_exc = exc
                if _is_rate_limit_error(exc):
                    rate_limited = True
                    logger.warning("DuckDuckGo rate-limited (attempt %d/%d): %s", attempt + 1, self.max_retries + 1, exc)
                else:
                    logger.warning("DuckDuckGo error (attempt %d/%d): %s", attempt + 1, self.max_retries + 1, exc)

            if attempt < self.max_retries:
                await asyncio.sleep(0.5 * (2**attempt))

        return [], ProviderStatus(
            provider=self.provider_name,
            available=True,
            succeeded=False,
            timed_out=timed_out,
            rate_limited=rate_limited,
            result_count=0,
            error_message=str(last_exc) if last_exc else "Unknown DuckDuckGo failure",
        )

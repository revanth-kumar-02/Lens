"""DuckDuckGo web discovery provider using HTTPX HTTP/1.1 HTML adapter with smart IPv6/IPv4 transport."""

from __future__ import annotations

import asyncio
import logging
import random
import socket
import threading
import time
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from bs4 import BeautifulSoup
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
_GLOBAL_DDG_SEMAPHORE = threading.Semaphore(1)
_LAST_DDG_REQUEST_AT: float = 0.0
_MIN_DDG_REQUEST_INTERVAL_SEC: float = 0.8

DDG_HTML_ENDPOINT = "https://html.duckduckgo.com/html/"
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


class DDGHttpStatusError(RuntimeError):
    """Raised when DuckDuckGo returns a non-200 HTTP status or challenge."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


class DDGChallengeError(DDGHttpStatusError):
    """Raised when DuckDuckGo returns HTTP 202 or an anti-bot challenge page."""


def _unwrap_ddg_redirect(raw_href: str) -> str:
    """Safely extract the target URL from DuckDuckGo's /l/?uddg=... redirect link."""
    href = raw_href.strip()
    if not href:
        return ""
    if href.startswith("//"):
        href = f"https:{href}"
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        uddg = qs.get("uddg")
        if uddg and uddg[0]:
            target = unquote(uddg[0]).strip()
            if target.startswith(("http://", "https://")):
                return target
    if href.startswith(("http://", "https://")):
        return href
    return ""


def parse_ddg_html(html_text: str, max_results: int = 8) -> list[dict[str, Any]]:
    """Parse DuckDuckGo HTML search results; raise DDGChallengeError on challenge pages."""
    low = html_text.lower()
    if any(m in low for m in ("anomaly-modal", "bots use duckduckgo", "please complete the following challenge")):
        raise DDGChallengeError(202, "DuckDuckGo returned an anti-bot challenge page.")

    soup = BeautifulSoup(html_text, "html.parser")
    results: list[dict[str, Any]] = []
    for block in soup.select("div.result"):
        link_el = block.select_one("a.result__a")
        if not link_el:
            continue
        title = link_el.get_text(" ", strip=True)
        url = _unwrap_ddg_redirect(str(link_el.get("href") or ""))
        snip_el = block.select_one(".result__snippet")
        snippet = snip_el.get_text(" ", strip=True) if snip_el else ""
        if title and url:
            results.append({"title": title, "href": url, "body": snippet})
            if len(results) >= max_results:
                break
    return results


def _prefer_ipv6_transport() -> bool:
    """Detect whether html.duckduckgo.com is reachable via IPv6 (e.g. NAT64 networks)."""
    try:
        infos = socket.getaddrinfo("html.duckduckgo.com", 443, socket.AF_INET6, socket.SOCK_STREAM)
        if not infos:
            return False
        addr = infos[0][4]
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as s:
            s.settimeout(1.5)
            s.connect(addr)
        return True
    except Exception:
        return False


def classify_ddg_error(exc: Exception) -> tuple[SearchErrorType, bool]:
    """Classify DuckDuckGo exceptions into SearchErrorType and retryability."""
    if isinstance(exc, DDGChallengeError):
        return SearchErrorType.SEARCH_RATE_LIMITED, False
    if isinstance(exc, DDGHttpStatusError):
        if exc.status_code == 403:
            return SearchErrorType.SEARCH_AUTH_FAILURE, False
        if exc.status_code == 429:
            return SearchErrorType.SEARCH_RATE_LIMITED, True
        if exc.status_code in (400, 422):
            return SearchErrorType.SEARCH_INVALID_REQUEST, False
        if exc.status_code >= 500:
            return SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE, True
        return SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE, False

    msg = str(exc).lower()
    if "no results found" in msg:
        return SearchErrorType.SEARCH_EMPTY_RESULTS, False
    if isinstance(exc, (TimeoutError, asyncio.TimeoutError, httpx.TimeoutException)) or "timed out" in msg or "timeout" in msg:
        return SearchErrorType.SEARCH_TIMEOUT, True
    if any(tok in msg for tok in ("ratelimit", "rate limit", "429", "too many requests")):
        return SearchErrorType.SEARCH_RATE_LIMITED, True
    return SearchErrorType.SEARCH_NETWORK_FAILURE, True


class DuckDuckGoProvider(BaseSearchProvider):
    """DuckDuckGo HTML search provider using HTTPX HTTP/1.1 with global concurrency control."""

    provider_name = ProviderName.DUCKDUCKGO

    def __init__(self, max_retries: int = 1, timeout_sec: float = 10.0) -> None:
        self.max_retries = max_retries
        self.timeout_sec = timeout_sec
        self._use_ipv6: bool | None = None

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

    def _get_transport(self) -> httpx.HTTPTransport:
        if self._use_ipv6 is None:
            self._use_ipv6 = _prefer_ipv6_transport()
        if self._use_ipv6:
            return httpx.HTTPTransport(local_address="::")
        return httpx.HTTPTransport()

    def _sync_ddgs_search(self, query: str, max_results: int, region: str) -> list[dict[str, Any]]:
        """Execute a single HTTP/1.1 POST to DuckDuckGo HTML endpoint under global semaphore."""
        timeout = httpx.Timeout(connect=5.0, read=self.timeout_sec, write=5.0, pool=5.0)
        global _LAST_DDG_REQUEST_AT
        with _GLOBAL_DDG_SEMAPHORE:
            elapsed = time.monotonic() - _LAST_DDG_REQUEST_AT
            if _LAST_DDG_REQUEST_AT > 0 and elapsed < _MIN_DDG_REQUEST_INTERVAL_SEC:
                time.sleep(_MIN_DDG_REQUEST_INTERVAL_SEC - elapsed)
            try:
                with httpx.Client(
                    http2=False,
                    transport=self._get_transport(),
                    headers=_BROWSER_HEADERS,
                    timeout=timeout,
                    follow_redirects=True,
                ) as client:
                    resp = client.post(
                        DDG_HTML_ENDPOINT,
                        data={"q": query, "kl": region or "in-en"},
                    )
            finally:
                _LAST_DDG_REQUEST_AT = time.monotonic()

        if resp.status_code == 202:
            raise DDGChallengeError(202, "DuckDuckGo returned HTTP 202 challenge.")
        if resp.status_code != 200:
            raise DDGHttpStatusError(
                resp.status_code, f"DuckDuckGo returned HTTP {resp.status_code}."
            )
        return parse_ddg_html(resp.text, max_results=max_results)

    async def search(
        self, request: SearchRequest
    ) -> tuple[list[SearchCandidate], ProviderStatus]:
        effective_query = self._build_query(request)
        t0 = time.perf_counter()
        last_exc: Exception | None = None
        last_err_type = SearchErrorType.SEARCH_NETWORK_FAILURE
        last_retryable = True
        attempts = 0
        attempt_timeout = min(request.timeout_sec, self.timeout_sec + 2.0)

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

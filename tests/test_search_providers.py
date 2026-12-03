"""Comprehensive mocked unit tests for DuckDuckGo + conditional Tavily SearchOrchestrator."""

from __future__ import annotations

import time
import pytest

from hacklens.config import ExecutionBudget, Settings
from hacklens.search.circuit_breaker import CircuitState, ProviderCircuitBreaker
from hacklens.search.duckduckgo_provider import DuckDuckGoProvider
from hacklens.search.schemas import (
    ProviderName,
    SearchErrorType,
    SearchRequest,
    SearchVerificationStatus,
)
from hacklens.search.search_orchestrator import SearchOrchestrator
from hacklens.search.tavily_provider import TavilyProvider


@pytest.mark.asyncio
async def test_duckduckgo_successful_search_and_provenance(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)

    def fake_ddgs(query: str, max_results: int, region: str):
        return [
            {
                "title": "SIH Privacy Preserving ML Problem Statement",
                "href": "https://sih.gov.in/ps/privacy-ml/",
                "body": "Federated learning for healthcare data privacy.",
            },
            {
                "title": "AI Governance Framework India",
                "href": "https://example.org/ai-governance",
                "body": "Guidelines on responsible AI.",
            },
        ]

    monkeypatch.setattr(ddg, "_sync_ddgs_search", fake_ddgs)
    req = SearchRequest(query="privacy preserving ML", max_results=5)
    cands, status = await ddg.search(req)

    assert status.succeeded is True
    assert status.provider == ProviderName.DUCKDUCKGO
    assert len(cands) == 2
    assert cands[0].verification_status == SearchVerificationStatus.OFFICIAL_SOURCE_CANDIDATE
    assert cands[1].verification_status == SearchVerificationStatus.SECONDARY_REFERENCE
    assert cands[0].publication_date is None  # Never fabricated
    assert cands[0].retrieved_at
    assert cands[0].discovering_query == "privacy preserving ML"


@pytest.mark.asyncio
async def test_tavily_successful_search(monkeypatch) -> None:
    tav = TavilyProvider(api_key="test-key-123", max_retries=0)

    def fake_tav(request: SearchRequest):
        return {
            "results": [
                {
                    "title": "Differential Privacy Benchmarks",
                    "url": "https://arxiv.org/abs/2401.0001",
                    "content": "Empirical bounds on DP-SGD.",
                    "published_date": "2024-01-15",
                }
            ]
        }

    monkeypatch.setattr(tav, "_sync_tavily_search", fake_tav)
    req = SearchRequest(query="differential privacy", require_deep_research=True)
    cands, status = await tav.search(req)

    assert status.succeeded is True
    assert status.provider == ProviderName.TAVILY
    assert len(cands) == 1
    assert cands[0].publication_date == "2024-01-15"


@pytest.mark.asyncio
async def test_tavily_not_invoked_when_ddg_sufficient(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)
    tav = TavilyProvider(api_key="test-key-123", max_retries=0)
    tav_called = False

    def fake_ddgs(query: str, max_results: int, region: str):
        return [
            {
                "title": "Privacy Preserving Machine Learning",
                "href": "https://sih.gov.in/ps/1",
                "body": "Federated privacy preserving machine learning.",
            },
            {
                "title": "Data Security in AI Pipelines",
                "href": "https://unstop.com/hackathons/2",
                "body": "Privacy preserving machine learning data security.",
            },
            {
                "title": "Secure AI Infrastructure",
                "href": "https://devfolio.co/hackathons/3",
                "body": "Privacy preserving machine learning infrastructure.",
            },
        ]

    def fake_tav(request: SearchRequest):
        nonlocal tav_called
        tav_called = True
        return {"results": []}

    monkeypatch.setattr(ddg, "_sync_ddgs_search", fake_ddgs)
    monkeypatch.setattr(tav, "_sync_tavily_search", fake_tav)

    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="test-key-123"),
        budget=ExecutionBudget(search_budget=20),
        ddg_provider=ddg,
        tavily_provider=tav,
        prefer_tavily_first=False,
    )
    req = SearchRequest(
        query="privacy preserving machine learning",
        domain_keywords=["privacy", "machine learning"],
        min_acceptable_results=3,
        min_relevance_threshold=0.25,
    )
    resp = await orch.search(req)

    assert resp.tavily_invoked is False
    assert tav_called is False
    assert resp.providers_used == [ProviderName.DUCKDUCKGO]
    assert len(resp.candidates) == 3


@pytest.mark.asyncio
async def test_tavily_invoked_when_ddg_insufficient_and_deduplicates(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)
    tav = TavilyProvider(api_key="test-key-123", max_retries=0)

    def fake_ddgs(query: str, max_results: int, region: str):
        return [
            {
                "title": "Privacy Preserving ML Overview",
                "href": "https://blog.example.com/privacy-ml/",
                "body": "Privacy preserving ML basics.",
            }
        ]

    def fake_tav(request: SearchRequest):
        return {
            "results": [
                {
                    "title": "Privacy Preserving ML Overview",
                    "url": "https://blog.example.com/privacy-ml",  # Canonical duplicate (no trailing slash)
                    "content": "Privacy preserving ML basics.",
                },
                {
                    "title": "SIH Privacy Preserving ML Challenge",
                    "url": "https://sih.gov.in/ps/privacy",
                    "content": "Official SIH problem statement on privacy preserving ML.",
                },
            ]
        }

    monkeypatch.setattr(ddg, "_sync_ddgs_search", fake_ddgs)
    monkeypatch.setattr(tav, "_sync_tavily_search", fake_tav)

    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="test-key-123"),
        budget=ExecutionBudget(search_budget=20),
        ddg_provider=ddg,
        tavily_provider=tav,
        prefer_tavily_first=False,
    )
    req = SearchRequest(
        query="privacy preserving ML",
        min_acceptable_results=3,
    )
    resp = await orch.search(req)

    assert resp.tavily_invoked is True
    assert set(resp.providers_used) == {ProviderName.DUCKDUCKGO, ProviderName.TAVILY}
    assert resp.deduplicated_removed_count >= 1
    assert len(resp.candidates) == 2


@pytest.mark.asyncio
async def test_provider_timeout_triggers_fallback(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)
    tav = TavilyProvider(api_key="test-key-123", max_retries=0)

    def slow_ddgs(query: str, max_results: int, region: str):
        time.sleep(1.5)
        return []

    def fake_tav(request: SearchRequest):
        return {
            "results": [
                {
                    "title": "Fallback Result",
                    "url": "https://sih.gov.in/ps/fallback",
                    "content": "Recovered via Tavily after DDG timeout.",
                }
            ]
        }

    monkeypatch.setattr(ddg, "_sync_ddgs_search", slow_ddgs)
    monkeypatch.setattr(tav, "_sync_tavily_search", fake_tav)

    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="test-key-123"),
        ddg_provider=ddg,
        tavily_provider=tav,
        prefer_tavily_first=False,
    )
    req = SearchRequest(query="timeout test", timeout_sec=1.0)
    resp = await orch.search(req)

    assert resp.provider_statuses[0].timed_out is True
    assert resp.tavily_invoked is True
    assert len(resp.candidates) == 1


@pytest.mark.asyncio
async def test_rate_limit_and_missing_tavily_key(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)
    tav = TavilyProvider(api_key="", max_retries=0)

    def rate_limited_ddgs(query: str, max_results: int, region: str):
        raise RuntimeError("429 Too Many Requests / Ratelimit")

    monkeypatch.setattr(ddg, "_sync_ddgs_search", rate_limited_ddgs)

    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key=""),
        ddg_provider=ddg,
        tavily_provider=tav,
    )
    req = SearchRequest(query="rate limit test")
    resp = await orch.search(req)

    assert resp.provider_statuses[0].rate_limited is True
    assert resp.tavily_invoked is False
    assert resp.provider_statuses[1].available is False
    assert resp.candidates == []


@pytest.mark.asyncio
async def test_both_providers_failing_and_invalid_response(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)
    tav = TavilyProvider(api_key="test-key-123", max_retries=0)

    def broken_ddgs(query: str, max_results: int, region: str):
        raise ConnectionError("Network unreachable")

    def invalid_tav(request: SearchRequest):
        return {"results": "not-a-list"}  # Invalid schema

    monkeypatch.setattr(ddg, "_sync_ddgs_search", broken_ddgs)
    monkeypatch.setattr(tav, "_sync_tavily_search", invalid_tav)

    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="test-key-123"),
        ddg_provider=ddg,
        tavily_provider=tav,
    )
    req = SearchRequest(query="failure resilience")
    resp = await orch.search(req)

    assert resp.candidates == []
    assert resp.all_providers_failed is True
    assert len(resp.provider_statuses) == 2
    assert all(not s.succeeded for s in resp.provider_statuses)


@pytest.mark.asyncio
async def test_tavily_auth_failure_not_retried_and_opens_circuit(monkeypatch) -> None:
    tav = TavilyProvider(api_key="bad-key", max_retries=2)
    calls = 0

    def auth_fail(request: SearchRequest):
        nonlocal calls
        calls += 1
        raise RuntimeError("401 Unauthorized: invalid API key")

    monkeypatch.setattr(tav, "_sync_tavily_search", auth_fail)
    ddg = DuckDuckGoProvider(max_retries=0)
    monkeypatch.setattr(ddg, "_sync_ddgs_search", lambda q, m, r: [])

    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="bad-key"),
        ddg_provider=ddg,
        tavily_provider=tav,
        prefer_tavily_first=True,
    )
    resp = await orch.search(SearchRequest(query="auth test"))
    assert calls == 1  # Non-retryable 401 must NOT retry
    assert resp.provider_statuses[0].error_type == SearchErrorType.SEARCH_AUTH_FAILURE
    assert orch.circuit_breakers[ProviderName.TAVILY].state == CircuitState.OPEN


@pytest.mark.asyncio
async def test_circuit_breaker_activation_and_recovery() -> None:
    cb = ProviderCircuitBreaker("test", failure_threshold=2, cooldown_sec=0.1)
    assert cb.state == CircuitState.CLOSED
    cb.record_failure()
    assert cb.state == CircuitState.CLOSED
    cb.record_failure()
    assert cb.state == CircuitState.OPEN
    assert cb.allow_request() is False

    time.sleep(0.15)
    assert cb.state == CircuitState.HALF_OPEN
    assert cb.allow_request() is True
    cb.record_success()
    assert cb.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_duplicate_query_caching_and_concurrent_batch_limits(monkeypatch) -> None:
    tav = TavilyProvider(api_key="ok-key", max_retries=0)
    calls = 0

    def fake_tav(request: SearchRequest):
        nonlocal calls
        calls += 1
        return {
            "results": [
                {
                    "title": f"Result for {request.query}",
                    "url": f"https://sih.gov.in/ps/{calls}",
                    "content": "Privacy preserving AI solutions.",
                }
            ]
        }

    monkeypatch.setattr(tav, "_sync_tavily_search", fake_tav)
    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="ok-key"),
        budget=ExecutionBudget(search_budget=20),
        tavily_provider=tav,
        prefer_tavily_first=True,
        max_provider_concurrency=2,
    )

    req = SearchRequest(query="privacy preserving AI", min_acceptable_results=1)
    r1 = await orch.search(req)
    r2 = await orch.search(req)  # Should hit cache
    assert r1.cache_hit is False
    assert r2.cache_hit is True
    assert calls == 1

    # Concurrent batch with duplicate requests
    reqs = [
        SearchRequest(query="query A", min_acceptable_results=1),
        SearchRequest(query="query A", min_acceptable_results=1),
        SearchRequest(query="query B", min_acceptable_results=1),
    ]
    batch_res = await orch.search_batch(reqs, max_concurrency=2)
    assert len(batch_res) == 3
    metrics = orch.get_metrics_summary()
    assert metrics["cache_hit_rate"] > 0.0


def test_ddg_html_parser_unwraps_redirects_and_skips_malformed() -> None:
    from hacklens.search.duckduckgo_provider import _unwrap_ddg_redirect, parse_ddg_html

    assert (
        _unwrap_ddg_redirect("//duckduckgo.com/l/?uddg=https%3A%2F%2Fsih.gov.in%2Fps&rut=abc")
        == "https://sih.gov.in/ps"
    )
    html = """
    <html><body>
      <div class="result">
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fsih.gov.in%2Fsih2025PS">SIH Problem Statements</a>
        <a class="result__snippet">Official Indian hackathon tracks and themes.</a>
      </div>
      <div class="result">
        <a class="result__a" href="">Missing URL should be skipped</a>
      </div>
      <div class="result">
        <a class="result__a" href="https://nitc.ac.in/hackathon">NITC Hackathon</a>
        <div class="result__snippet">24-hour AI hackathon.</div>
      </div>
    </body></html>
    """
    items = parse_ddg_html(html, max_results=5)
    assert len(items) == 2
    assert items[0]["href"] == "https://sih.gov.in/sih2025PS"
    assert items[0]["title"] == "SIH Problem Statements"
    assert "Official Indian hackathon" in items[0]["body"]
    assert items[1]["href"] == "https://nitc.ac.in/hackathon"

    assert parse_ddg_html("<html><body><div>no results</div></body></html>") == []


def test_ddg_html_parser_detects_challenge_page() -> None:
    import pytest as _pytest
    from hacklens.search.duckduckgo_provider import DDGChallengeError, parse_ddg_html

    challenge_html = '<html><body><div class="anomaly-modal__title">Bots use DuckDuckGo too.</div></body></html>'
    with _pytest.raises(DDGChallengeError):
        parse_ddg_html(challenge_html)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status_code", "expected_error", "expected_calls"),
    [
        (202, SearchErrorType.SEARCH_RATE_LIMITED, 1),
        (403, SearchErrorType.SEARCH_AUTH_FAILURE, 1),
        (429, SearchErrorType.SEARCH_RATE_LIMITED, 2),
        (503, SearchErrorType.SEARCH_PROVIDER_UNAVAILABLE, 2),
    ],
)
async def test_ddg_http_status_classification_and_retry_policy(
    monkeypatch, status_code: int, expected_error: SearchErrorType, expected_calls: int
) -> None:
    import httpx

    ddg = DuckDuckGoProvider(max_retries=1, timeout_sec=5.0)
    monkeypatch.setattr("hacklens.search.duckduckgo_provider._MIN_DDG_REQUEST_INTERVAL_SEC", 0.0)
    calls = 0

    class FakeResponse:
        def __init__(self, code: int, text: str = ""):
            self.status_code = code
            self.text = text

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs.get("http2") is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, data=None):
            nonlocal calls
            calls += 1
            return FakeResponse(status_code, "")

    monkeypatch.setattr(httpx, "Client", FakeClient)

    cands, status = await ddg.search(SearchRequest(query="status test"))
    assert cands == []
    assert status.succeeded is False
    assert status.error_type == expected_error
    assert calls == expected_calls


@pytest.mark.asyncio
async def test_ddg_http11_transport_parses_results_and_empty_results(monkeypatch) -> None:
    import httpx

    ddg = DuckDuckGoProvider(max_retries=0, timeout_sec=5.0)
    monkeypatch.setattr("hacklens.search.duckduckgo_provider._MIN_DDG_REQUEST_INTERVAL_SEC", 0.0)
    html_payload = (
        '<div class="result">'
        '<a class="result__a" href="https://www.sih.gov.in/">Smart India Hackathon</a>'
        '<a class="result__snippet">National innovation challenge.</a>'
        "</div>"
    )
    bodies = [html_payload, "<html><body>No results</body></html>"]

    class FakeResponse:
        def __init__(self, text: str):
            self.status_code = 200
            self.text = text

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs.get("http2") is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, data=None):
            return FakeResponse(bodies.pop(0))

    monkeypatch.setattr(httpx, "Client", FakeClient)

    cands, status = await ddg.search(SearchRequest(query="Smart India Hackathon"))
    assert status.succeeded is True
    assert len(cands) == 1
    assert cands[0].url == "https://www.sih.gov.in/"

    empty_cands, empty_status = await ddg.search(SearchRequest(query="empty query"))
    assert empty_cands == []
    assert empty_status.succeeded is True
    assert empty_status.result_count == 0


@pytest.mark.asyncio
async def test_ddg_provider_enforces_hard_deadline(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0, timeout_sec=1.0)

    def slow_search(query: str, max_results: int, region: str):
        time.sleep(1.5)
        return []

    monkeypatch.setattr(ddg, "_sync_ddgs_search", slow_search)
    cands, status = await ddg.search(SearchRequest(query="deadline test", timeout_sec=1.0))
    assert cands == []
    assert status.succeeded is False
    assert status.timed_out is True
    assert status.error_type == SearchErrorType.SEARCH_TIMEOUT


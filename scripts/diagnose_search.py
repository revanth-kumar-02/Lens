"""Standalone isolated diagnostic script for DuckDuckGo (ddgs) and Tavily providers."""

from __future__ import annotations

import importlib.metadata
import time

from ddgs import DDGS
from tavily import TavilyClient

from hacklens.config import get_settings


def test_ddg(label: str, query: str, backend: str = "auto", timeout: int = 10) -> None:
    t0 = time.perf_counter()
    try:
        with DDGS(timeout=timeout) as ddgs:
            results = list(ddgs.text(query, max_results=5, backend=backend) or [])
        elapsed = time.perf_counter() - t0
        print(f"[{label}] status=OK elapsed={elapsed:.2f}s results={len(results)} backend={backend}")
    except Exception as exc:
        elapsed = time.perf_counter() - t0
        print(f"[{label}] status=FAIL elapsed={elapsed:.2f}s exc={type(exc).__name__} msg={exc}")


def test_tavily(label: str, query: str, search_depth: str = "basic", timeout: float = 15.0) -> None:
    settings = get_settings()
    if not settings.has_tavily:
        print(f"[{label}] status=SKIPPED reason=TAVILY_API_KEY_NOT_SET")
        return
    t0 = time.perf_counter()
    try:
        client = TavilyClient(api_key=settings.tavily_api_key)
        resp = client.search(
            query=query,
            max_results=5,
            search_depth=search_depth,
            timeout=timeout,
        )
        elapsed = time.perf_counter() - t0
        results = resp.get("results", []) if isinstance(resp, dict) else []
        print(f"[{label}] status=OK elapsed={elapsed:.2f}s results={len(results)} depth={search_depth}")
    except Exception as exc:
        elapsed = time.perf_counter() - t0
        print(f"[{label}] status=FAIL elapsed={elapsed:.2f}s exc={type(exc).__name__} msg={exc}")


def main() -> None:
    print("ddgs version:", importlib.metadata.version("ddgs"))
    print("tavily-python version:", importlib.metadata.version("tavily-python"))
    print("-" * 72)

    # A. DuckDuckGo simple query
    test_ddg("DDG-Simple-Auto", "Python hackathon India", backend="auto")
    test_ddg("DDG-Simple-DuckDuckGo", "Python hackathon India", backend="duckduckgo")

    # B. DuckDuckGo realistic hackathon query
    test_ddg(
        "DDG-Realistic-Auto",
        'site:sih.gov.in "Digital privacy-aware AI solutions" "problem statement"',
        backend="auto",
    )
    test_ddg(
        "DDG-Realistic-Simple",
        "Smart India Hackathon digital privacy AI problem statement",
        backend="auto",
    )

    # C. Tavily simple query
    test_tavily("Tavily-Simple-Basic", "Python hackathon India", search_depth="basic")

    # D. Tavily realistic hackathon query
    test_tavily(
        "Tavily-Realistic-Basic",
        "Digital privacy-aware AI solutions hackathon problem statements India",
        search_depth="basic",
    )


if __name__ == "__main__":
    main()

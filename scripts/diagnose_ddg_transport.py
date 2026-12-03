"""Isolated DuckDuckGo transport diagnostic: DDGS vs HTTPX HTTP/1.1 vs HTTPX HTTP/2 vs TCP/TLS."""

from __future__ import annotations

import importlib.metadata
import socket
import ssl
import sys
import time

import httpx
from bs4 import BeautifulSoup
from ddgs import DDGS

URL = "https://html.duckduckgo.com/html/"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def test_d_dns_tcp_tls() -> None:
    print("=== Test D: DNS, TCP Connect, TLS Handshake ===")
    t0 = time.perf_counter()
    try:
        infos = socket.getaddrinfo("html.duckduckgo.com", 443, type=socket.SOCK_STREAM)
        ips = sorted({i[4][0] for i in infos})
        print(f"DNS OK ({time.perf_counter()-t0:.2f}s): {ips}")
    except Exception as exc:
        print(f"DNS FAIL: {type(exc).__name__}: {exc}")
        return

    t1 = time.perf_counter()
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection(("html.duckduckgo.com", 443), timeout=8.0) as sock:
            with ctx.wrap_socket(sock, server_hostname="html.duckduckgo.com") as ssock:
                print(
                    f"TCP+TLS OK ({time.perf_counter()-t1:.2f}s): "
                    f"version={ssock.version()} cipher={ssock.cipher()[0]}"
                )
    except Exception as exc:
        print(f"TCP+TLS FAIL ({time.perf_counter()-t1:.2f}s): {type(exc).__name__}: {exc}")


def test_a_ddgs() -> None:
    print("\n=== Test A: ddgs==9.16.1 (backend='duckduckgo') ===")
    t0 = time.perf_counter()
    try:
        with DDGS(timeout=10) as d:
            res = list(d.text("Python hackathon India", max_results=5, backend="duckduckgo") or [])
        print(f"DDGS OK ({time.perf_counter()-t0:.2f}s): results={len(res)}")
    except Exception as exc:
        print(f"DDGS FAIL ({time.perf_counter()-t0:.2f}s): {type(exc).__name__}: {exc}")


def test_httpx(label: str, http2: bool) -> None:
    print(f"\n=== {label} (http2={http2}) ===")
    t0 = time.perf_counter()
    try:
        timeout = httpx.Timeout(connect=6.0, read=10.0, write=6.0, pool=6.0)
        with httpx.Client(http2=http2, headers=HEADERS, timeout=timeout, follow_redirects=True) as client:
            resp = client.post(URL, data={"q": "Python hackathon India", "kl": "in-en"})
        elapsed = time.perf_counter() - t0
        soup = BeautifulSoup(resp.text, "html.parser")
        links = soup.select("a.result__a")
        is_challenge = "anomaly" in resp.text.lower() or "captcha" in resp.text.lower() or resp.status_code == 202
        print(
            f"HTTPX OK ({elapsed:.2f}s): status={resp.status_code} http_ver={resp.http_version} "
            f"results={len(links)} challenge={is_challenge} bytes={len(resp.text)}"
        )
    except Exception as exc:
        print(f"HTTPX FAIL ({time.perf_counter()-t0:.2f}s): {type(exc).__name__}: {exc}")


def main() -> None:
    print("Python:", sys.version.split()[0])
    print("ddgs:", importlib.metadata.version("ddgs"))
    print("httpx:", importlib.metadata.version("httpx"))
    print("primp:", importlib.metadata.version("primp"))
    test_d_dns_tcp_tls()
    test_a_ddgs()
    test_httpx("Test B: HTTPX HTTP/1.1", http2=False)
    try:
        test_httpx("Test C: HTTPX HTTP/2", http2=True)
    except ImportError as exc:
        print(f"\n=== Test C: HTTPX HTTP/2 ===\nSKIPPED (h2 package not installed): {exc}")


if __name__ == "__main__":
    main()

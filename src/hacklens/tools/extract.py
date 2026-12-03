"""Web content extraction with prompt-injection sanitization."""

from __future__ import annotations

import logging
import re

import httpx
from bs4 import BeautifulSoup
from tavily import TavilyClient

from hacklens.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Patterns commonly used in indirect prompt injection attacks in web pages
_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"<\|im_start\|>|<\|im_end\|>|\[INST\]|\[/INST\]", re.IGNORECASE),
    re.compile(r"^\s*(system|assistant|developer)\s*:\s*", re.IGNORECASE | re.MULTILINE),
]


def sanitize_untrusted_text(raw_text: str, max_chars: int = 8000) -> str:
    """Sanitize untrusted web text to mitigate indirect prompt injection."""
    if not raw_text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", raw_text)
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_INSTRUCTION_PATTERN]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_chars]


class ContentExtractor:
    """Extracts and sanitizes text from web URLs using Tavily Extract or HTTP/BS4."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def extract_url(self, url: str, max_chars: int = 6000) -> str:
        """Fetch and return sanitized readable text for a URL. Never executes scripts."""
        if not url or not url.startswith(("http://", "https://")):
            return ""

        if self.settings.has_tavily:
            try:
                client = TavilyClient(api_key=self.settings.tavily_api_key)
                resp = client.extract(urls=[url])
                results = resp.get("results", [])
                if results and results[0].get("raw_content"):
                    return sanitize_untrusted_text(results[0]["raw_content"], max_chars=max_chars)
            except Exception as exc:
                logger.debug("Tavily extract failed for %s: %s", url, exc)

        try:
            headers = {
                "User-Agent": "HackLensAI-ResearchBot/1.0 (+https://hacklens.local)",
                "Accept": "text/html,application/xhtml+xml,text/plain",
            }
            with httpx.Client(
                timeout=self.settings.http_timeout_sec,
                follow_redirects=True,
                headers=headers,
            ) as client:
                resp = client.get(url)
                resp.raise_for_status()
                content_type = resp.headers.get("content-type", "").lower()
                if "text/html" in content_type or "xhtml" in content_type:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    for tag in soup(["script", "style", "noscript", "iframe", "svg", "nav", "footer"]):
                        tag.decompose()
                    text = soup.get_text(separator=" ", strip=True)
                    return sanitize_untrusted_text(text, max_chars=max_chars)
                if "text/plain" in content_type:
                    return sanitize_untrusted_text(resp.text, max_chars=max_chars)
        except Exception as exc:
            logger.debug("HTTP extract failed for %s: %s", url, exc)
        return ""

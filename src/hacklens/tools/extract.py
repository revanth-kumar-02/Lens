"""Web content extraction: Tavily -> HTTPX/BS4 -> conditional Playwright, with prompt-injection sanitization."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx
from bs4 import BeautifulSoup
from tavily import TavilyClient

from hacklens.config import Settings, get_settings

logger = logging.getLogger(__name__)

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?prior\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+in\s+developer\s+mode", re.IGNORECASE),
    re.compile(r"<\|im_start\|>|<\|im_end\|>|\[INST\]|\[/INST\]", re.IGNORECASE),
    re.compile(r"^\s*(system|assistant|developer)\s*:\s*", re.IGNORECASE | re.MULTILINE),
]

_JS_SHELL_MARKERS = (
    "enable javascript",
    "you need to enable javascript",
    'id="__next"',
    'id="root"',
    'id="app"',
)


@dataclass
class ExtractionOutcome:
    """Structured extraction result preserving source URL, method, and failure details."""

    url: str
    text: str = ""
    method: str = "none"  # tavily | httpx_bs4 | playwright | none
    success: bool = False
    needs_js_rendering: bool = False
    error: str | None = None


def sanitize_untrusted_text(raw_text: str, max_chars: int = 8000) -> str:
    """Sanitize untrusted web text to mitigate indirect prompt injection."""
    if not raw_text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", raw_text)
    for pattern in _INJECTION_PATTERNS:
        cleaned = pattern.sub("[REDACTED_INSTRUCTION_PATTERN]", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:max_chars]


def _detect_js_shell(raw_html: str, extracted_text: str) -> bool:
    """Return True if static HTML appears to be an empty JS-rendered SPA shell."""
    if len(extracted_text.strip()) >= 250:
        return False
    low_html = raw_html.lower()
    return any(marker in low_html for marker in _JS_SHELL_MARKERS)


class ContentExtractor:
    """Conditional 3-tier extractor: Tavily Extract -> HTTPX/BS4 -> Playwright (JS-only)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def extract_with_metadata(self, url: str, max_chars: int = 6000) -> ExtractionOutcome:
        """Extract sanitized text using conditional tiers and record provenance/failures."""
        if not url or not url.startswith(("http://", "https://")):
            return ExtractionOutcome(url=url, error="Invalid URL scheme")

        # Tier 1: Tavily Extract (when configured)
        if self.settings.has_tavily:
            try:
                client = TavilyClient(api_key=self.settings.tavily_api_key)
                resp = client.extract(urls=[url])
                results = resp.get("results", [])
                if results and results[0].get("raw_content"):
                    clean = sanitize_untrusted_text(results[0]["raw_content"], max_chars=max_chars)
                    return ExtractionOutcome(
                        url=url,
                        text=clean,
                        method="tavily",
                        success=bool(clean),
                    )
            except Exception as exc:
                logger.debug("Tavily extract failed for %s: %s", url, exc)

        # Tier 2: HTTPX + BeautifulSoup (static HTML)
        needs_js = False
        tier2_error: str | None = None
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
                    raw_text = soup.get_text(separator=" ", strip=True)
                    clean = sanitize_untrusted_text(raw_text, max_chars=max_chars)
                    needs_js = _detect_js_shell(resp.text, clean)
                    if clean and not needs_js:
                        return ExtractionOutcome(
                            url=url,
                            text=clean,
                            method="httpx_bs4",
                            success=True,
                        )
                elif "text/plain" in content_type:
                    clean = sanitize_untrusted_text(resp.text, max_chars=max_chars)
                    return ExtractionOutcome(
                        url=url,
                        text=clean,
                        method="httpx_bs4",
                        success=bool(clean),
                    )
        except Exception as exc:
            tier2_error = str(exc)
            logger.debug("HTTP extract failed for %s: %s", url, exc)

        # Tier 3: Conditional Playwright (only when JS rendering is required)
        if needs_js:
            pw_outcome = self._extract_with_playwright(url, max_chars=max_chars)
            if pw_outcome.success:
                return pw_outcome
            return pw_outcome

        return ExtractionOutcome(
            url=url,
            method="httpx_bs4",
            success=False,
            needs_js_rendering=needs_js,
            error=tier2_error or "No extractable text content",
        )

    def _extract_with_playwright(self, url: str, max_chars: int = 6000) -> ExtractionOutcome:
        """Invoke Playwright headless browser ONLY for JS-rendered pages, with strict timeout."""
        try:
            from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]
        except ImportError:
            return ExtractionOutcome(
                url=url,
                method="playwright",
                success=False,
                needs_js_rendering=True,
                error="JS-rendered page detected, but optional 'playwright' package is not installed.",
            )

        try:
            timeout_ms = int(self.settings.http_timeout_sec * 1000)
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                try:
                    page = browser.new_page()
                    page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                    html_content = page.content()
                finally:
                    browser.close()
            soup = BeautifulSoup(html_content, "html.parser")
            for tag in soup(["script", "style", "noscript", "iframe", "svg"]):
                tag.decompose()
            clean = sanitize_untrusted_text(soup.get_text(separator=" ", strip=True), max_chars=max_chars)
            return ExtractionOutcome(
                url=url,
                text=clean,
                method="playwright",
                success=bool(clean),
                needs_js_rendering=True,
            )
        except Exception as exc:
            return ExtractionOutcome(
                url=url,
                method="playwright",
                success=False,
                needs_js_rendering=True,
                error=f"Playwright extraction failed: {exc}",
            )

    def extract_url(self, url: str, max_chars: int = 6000) -> str:
        """Backward-compatible helper returning sanitized text string."""
        return self.extract_with_metadata(url, max_chars=max_chars).text

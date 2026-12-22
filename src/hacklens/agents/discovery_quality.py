"""Production-grade discovery quality pipeline for HackLens AI.

Provides:
- Strict URL normalization (lowercased host, fragment/tracking removal, default port stripping)
- Content & title cleaning preserving original raw content for auditing
- Strict SHA-256 deduplication on (normalized_source_url, normalized_content_hash)
- Deterministic noise filtering (winners/results, team PPT templates, news posts, boilerplate, journal PDFs)
- PDF-specific screening
- 3-way classification: official_problem_statement | hackathon_event_page | rejected_noise
- Batched OpenRouter LLM extraction for ambiguous candidates only
- Independent query relevance scoring
- Structured Pydantic v2 QualityAudit output
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections import Counter
from typing import Any, Literal
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

ClassificationCategory = Literal[
    "official_problem_statement",
    "hackathon_event_page",
    "rejected_noise",
]

_TRACKING_PARAMS = {
    "fbclid",
    "gclid",
    "dclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "igshid",
    "ref",
    "ref_src",
    "source",
}

_INVALID_TITLES = {
    "451",
    "404",
    "403",
    "500",
    "untitled",
    "document",
    "index",
    "home",
    "page",
    "none",
    "null",
    "n/a",
}

_WINNER_URL_PATTERNS = re.compile(
    r"(?:final[-_]result|past[-_]winners?|/winners?/|winners?[_-]\d{4}|/leaderboard|/rankings?)",
    re.IGNORECASE,
)

_TEMPLATE_URL_PATTERNS = re.compile(
    r"(?:/uploads/template/|presentation[-_]template|team[-_]presentation|submission[-_]template|sample[-_]ppt|pitch[-_]deck[-_]template)",
    re.IGNORECASE,
)

_ACADEMIC_PDF_URL_PATTERNS = re.compile(
    r"(?:/article/download/|papjournals\.com|ijert\.org|irjet\.net|ijsrp\.org|arxiv\.org/pdf/)",
    re.IGNORECASE,
)

_NEWS_WINNERS_PATTERNS = re.compile(
    r"(?:\bwon a hackathon\b|\bwins?\s+(?:first|1st|top)\s+prize\b|\bteam\s+[–—-].*\bwon\b|\bprize is a fully[- ]paid\b|\bpast winners?\b)",
    re.IGNORECASE,
)

_ERROR_TITLE_PATTERNS = re.compile(
    r"^(?:404\s+not\s+found|403\s+forbidden|access\s+denied|page\s+not\s+found|error\s+\d{3})\b",
    re.IGNORECASE,
)

_BOILERPLATE_PHRASES = (
    "skip to content",
    "cover image for",
    "accept all cookies",
    "manage cookie preferences",
    "all rights reserved",
    "enable javascript to run this app",
)

_PS_STRONG_SIGNALS = (
    "problem statement",
    "problem id",
    "challenge description",
    "the challenge:",
    "objective:",
    "expected outcome",
    "proposed solution",
    "technical requirements",
    "detailed problem statements",
    "statement :",
    "sub-area",
    "development of a solution",
    "problem:",
)

_EVENT_SIGNALS = (
    "registration",
    "register now",
    "stages and timelines",
    "prizes",
    "prize pool",
    "eligibility",
    "team formation",
    "all that you need to know about",
    "ppt submission",
    "offline round",
    "shortlisted teams",
    "evaluation:",
)

_OFFICIAL_GOV_HOSTS = (
    "sih.gov.in",
    "mic.gov.in",
    "innovateindia.mygov.in",
    "mygov.in",
    "meity.gov.in",
    "dst.gov.in",
    "startupindia.gov.in",
)

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "using",
    "based", "across", "around", "about", "find", "search", "statements",
    "statement", "problem", "hackathon", "hackathons", "indian", "india",
    "smart", "innovation", "challenge", "solution", "solutions",
}


class CandidateClassification(BaseModel):
    category: ClassificationCategory
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    rejection_reason: str | None = None


class QualityProblemStatement(BaseModel):
    title: str
    domain: str | None = None
    ministry_or_organizer: str | None = None
    problem_summary: str
    source_url: str
    source_type: str = "web_page"
    classification_confidence: float = Field(ge=0.0, le=1.0)
    source_authenticity: str = "unverified"
    evidence_text: str = ""
    content_hash: str
    query_relevance: float = Field(default=0.0, ge=0.0, le=1.0)


class QualityAudit(BaseModel):
    input_count: int = 0
    unique_count: int = 0
    duplicate_count: int = 0
    rejected_count: int = 0
    problem_statement_count: int = 0
    event_page_count: int = 0
    llm_processed_count: int = 0
    extraction_failure_count: int = 0
    rejection_counts: dict[str, int] = Field(default_factory=dict)


class EvaluatedCandidate(BaseModel):
    original_title: str
    original_url: str
    original_description: str
    normalized_url: str
    cleaned_title: str
    cleaned_content: str
    content_hash: str
    classification: CandidateClassification
    source_authenticity: str = "unverified"
    query_relevance: float = 0.0
    domain: str | None = None
    ministry_or_organizer: str | None = None
    evidence_text: str = ""


class _LLMBatchItem(BaseModel):
    index: int
    category: ClassificationCategory
    confidence: float = Field(ge=0.0, le=1.0)
    reason: str
    rejection_reason: str | None = None
    clean_title: str | None = None
    domain: str | None = None
    ministry_or_organizer: str | None = None
    problem_summary: str | None = None
    evidence_text: str | None = None


class _LLMBatchResponse(BaseModel):
    items: list[_LLMBatchItem] = Field(default_factory=list)


def normalize_url(raw_url: str) -> str | None:
    """Strictly normalize HTTP/HTTPS URLs while preserving meaningful query params."""
    if not raw_url or not isinstance(raw_url, str):
        return None
    candidate = raw_url.strip()
    if not candidate:
        return None
    try:
        parsed = urlparse(candidate)
    except Exception:
        return None

    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        return None
    hostname = (parsed.hostname or "").lower()
    if not hostname or "." not in hostname:
        return None

    port = parsed.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None
    netloc = f"{hostname}:{port}" if port else hostname

    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]

    clean_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS
    ]
    clean_params.sort()
    query = urlencode(clean_params)

    return urlunparse((scheme, netloc, path, "", query, ""))


def clean_content_text(raw_text: str) -> str:
    """Strip HTML tags, markdown images/links, raw URLs, boilerplate, and repeated whitespace."""
    if not raw_text:
        return ""
    text = raw_text
    # Remove HTML scripts/styles and tags
    text = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    # Remove markdown image syntax ![alt](url)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    # Replace markdown links [label](url) -> label
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    # Strip raw URLs
    text = re.sub(r"https?://\S+", " ", text)
    # Strip leading markdown heading markers and repeated cover-image prefixes
    text = re.sub(r"(?m)^#+\s*", "", text)
    text = re.sub(r"#+\s*", " ", text)
    text = re.sub(r"Cover image for\s+[A-Za-z0-9._-]+", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\bSkip to content\b(\s+CONTACT)?", " ", text, flags=re.IGNORECASE)
    # Strip excessive table separators
    text = re.sub(r"\|[-:\s|]{3,}\|", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_title(raw_title: str, cleaned_content: str = "", url: str = "") -> str:
    """Return a clean human-readable title, recovering from content headings if raw title is invalid."""
    title = re.sub(r"\s+", " ", (raw_title or "").strip())
    title = re.sub(r"\s*\|\s*(?:Devfolio|Unstop|CNI)\s*$", "", title, flags=re.IGNORECASE).strip()

    is_url_title = title.lower().startswith(("http://", "https://"))
    is_numeric = bool(re.fullmatch(r"\d+", title))
    is_invalid = (not title) or (title.lower() in _INVALID_TITLES) or is_numeric or is_url_title

    if not is_invalid:
        return title[:180]

    # Recover from first meaningful heading/sentence in cleaned content
    if cleaned_content:
        for seg in re.split(r"[.!?\n]", cleaned_content):
            cand = seg.strip(" -:*#|")
            if 10 <= len(cand) <= 120 and not cand.lower().startswith(("skip to", "cover image")):
                return cand

    # Fallback to readable URL slug
    if url:
        slug = urlparse(url).path.rstrip("/").split("/")[-1]
        slug = re.sub(r"\.[a-z0-9]{2,5}$", "", slug, flags=re.IGNORECASE)
        slug = re.sub(r"[_-]+", " ", slug).strip()
        if len(slug) >= 6 and slug.lower() not in _INVALID_TITLES:
            return slug.title()[:140]

    return title or "Untitled Candidate"


def compute_content_hash(cleaned_content: str) -> str:
    """SHA-256 hash of normalized content text."""
    normalized = re.sub(r"\s+", " ", (cleaned_content or "").strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def strict_deduplicate_records(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Deduplicate strictly by (normalized_source_url, normalized_content_hash).

    - Same normalized URL + same hash -> duplicate (dropped).
    - Same normalized URL + different hash -> kept as separate version.
    - Different normalized URLs + same hash -> kept as distinct sources.
    """
    seen: set[tuple[str, str]] = set()
    unique: list[dict[str, Any]] = []
    duplicate_count = 0

    for rec in records:
        norm_url = normalize_url(str(rec.get("source_url", "")))
        if not norm_url:
            unique.append(rec)
            continue
        cleaned = clean_content_text(str(rec.get("description", "")))
        content_hash = rec.get("content_hash") or compute_content_hash(cleaned)
        key = (norm_url, content_hash)
        if key in seen:
            duplicate_count += 1
            continue
        seen.add(key)
        enriched = dict(rec)
        enriched["normalized_source_url"] = norm_url
        enriched["content_hash"] = content_hash
        unique.append(enriched)

    return unique, duplicate_count


def assess_authenticity_label(normalized_url: str) -> str:
    host = (urlparse(normalized_url).hostname or "").lower()
    if any(h in host for h in _OFFICIAL_GOV_HOSTS):
        return "official_government"
    if host.endswith((".gov.in", ".ac.in", ".edu.in")):
        return "official_academic_or_gov"
    if any(h in host for h in ("devfolio.co", "unstop.com", "hackerearth.com", "devpost.com")):
        return "recognized_platform"
    return "public_web"


def score_query_relevance(query: str, title: str, content: str) -> float:
    """Compute independent query relevance score [0.0, 1.0] from domain/keyword overlap."""
    q_tokens = {
        t.lower()
        for t in re.findall(r"[A-Za-z][A-Za-z0-9]{2,}", query or "")
        if t.lower() not in _STOPWORDS
    }
    if not q_tokens:
        return 0.0
    haystack = f"{title} {content}".lower()
    hits = 0
    for tok in q_tokens:
        if tok in haystack or (len(tok) >= 5 and tok[:5] in haystack):
            hits += 1
    return round(min(1.0, hits / max(1, min(len(q_tokens), 6))), 3)


def screen_pdf_metadata(
    url: str,
    title: str,
    raw_content: str,
    page_count: int | None = None,
) -> tuple[bool, str | None]:
    """Screen PDFs using URL context and content signals (not filename alone)."""
    low_url = url.lower()
    low_text = f"{title} {raw_content}".lower()

    if _TEMPLATE_URL_PATTERNS.search(low_url):
        return True, "submission_template_pdf"
    if "technical approach" in low_text and ("team" in low_text or "sirius" in low_text) and "problem statement" not in low_text:
        return True, "team_presentation_pdf"
    if _ACADEMIC_PDF_URL_PATTERNS.search(low_url):
        return True, "academic_journal_pdf"
    if page_count is not None and page_count > 0 and len(raw_content.strip()) < 80:
        return True, "empty_or_scanned_pdf"
    return False, None


def check_deterministic_noise(
    normalized_url: str,
    raw_title: str,
    raw_content: str,
    cleaned_content: str,
) -> str | None:
    """Return explicit rejection reason if deterministically noise, else None."""
    low_url = normalized_url.lower()
    low_title = (raw_title or "").strip().lower()
    low_raw = (raw_content or "").lower()
    low_clean = (cleaned_content or "").lower()

    if _WINNER_URL_PATTERNS.search(low_url):
        return "winners_or_results_page"

    if _TEMPLATE_URL_PATTERNS.search(low_url):
        return "submission_template"

    if _ERROR_TITLE_PATTERNS.search(low_title):
        return "invalid_error_page_title"

    if low_title in _INVALID_TITLES or bool(re.fullmatch(r"\d+", low_title)):
        if _ACADEMIC_PDF_URL_PATTERNS.search(low_url):
            return "academic_journal_pdf"

    if _ACADEMIC_PDF_URL_PATTERNS.search(low_url):
        return "academic_journal_pdf"

    if _NEWS_WINNERS_PATTERNS.search(low_title) or _NEWS_WINNERS_PATTERNS.search(low_raw[:300]):
        return "past_winners_news_article"

    if "skip to content" in low_raw and len(low_clean) < 60:
        return "boilerplate_navigation_only"

    if "access denied" in low_clean[:120] and len(low_clean) < 200:
        return "access_denied_page"

    # Markdown table dump of team IDs/winners with no problem prose
    if raw_content.count("|") >= 12 and not any(s in low_clean for s in _PS_STRONG_SIGNALS):
        return "winners_or_results_table"

    if len(low_clean) < 35:
        return "insufficient_extracted_content"

    # Check PDF-specific signals if URL points to a PDF
    if ".pdf" in low_url:
        is_bad_pdf, pdf_reason = screen_pdf_metadata(normalized_url, raw_title, raw_content)
        if is_bad_pdf:
            return pdf_reason

    return None


def classify_candidate_deterministic(
    normalized_url: str,
    raw_title: str,
    raw_content: str,
) -> tuple[CandidateClassification | None, str, str]:
    """Run deterministic noise filter + rule-based 3-way classification.

    Returns (classification_or_None_if_ambiguous, cleaned_title, cleaned_content).
    """
    cleaned_content = clean_content_text(raw_content)
    resolved_title = clean_title(raw_title, cleaned_content, normalized_url)

    noise_reason = check_deterministic_noise(normalized_url, raw_title, raw_content, cleaned_content)
    if noise_reason:
        return (
            CandidateClassification(
                category="rejected_noise",
                confidence=0.92,
                reason=f"Deterministically rejected as {noise_reason}.",
                rejection_reason=noise_reason,
            ),
            resolved_title,
            cleaned_content,
        )

    low_clean = f"{resolved_title} {cleaned_content}".lower()
    ps_hits = [s for s in _PS_STRONG_SIGNALS if s in low_clean]
    event_hits = [s for s in _EVENT_SIGNALS if s in low_clean]
    is_pdf = ".pdf" in normalized_url.lower()

    # Strong combined evidence for official problem statement
    if len(ps_hits) >= 2 or (is_pdf and len(ps_hits) >= 1 and len(cleaned_content) >= 100):
        return (
            CandidateClassification(
                category="official_problem_statement",
                confidence=min(0.95, 0.72 + 0.08 * len(ps_hits)),
                reason=f"Contains multiple problem statement signals: {', '.join(ps_hits[:3])}.",
            ),
            resolved_title,
            cleaned_content,
        )

    # Strong evidence for general hackathon event page (no detailed PS text)
    if len(event_hits) >= 2 and len(ps_hits) == 0:
        return (
            CandidateClassification(
                category="hackathon_event_page",
                confidence=min(0.9, 0.68 + 0.06 * len(event_hits)),
                reason=f"Event metadata present without detailed PS: {', '.join(event_hits[:3])}.",
            ),
            resolved_title,
            cleaned_content,
        )

    # Ambiguous — leave for optional batched LLM classification
    return None, resolved_title, cleaned_content


def classify_ambiguous_batch(
    ambiguous: list[dict[str, Any]],
    query: str,
    llm_client: Any | None,
    batch_size: int = 6,
) -> dict[int, _LLMBatchItem]:
    """Batch-classify ambiguous candidates using OpenRouter/Groq at temperature=0."""
    results: dict[int, _LLMBatchItem] = {}
    if not ambiguous or llm_client is None or not getattr(llm_client, "is_configured", False):
        return results

    system_prompt = (
        "You are HackLens AI's strict discovery classifier. "
        "Classify each candidate using ONLY the supplied evidence into exactly one of: "
        "'official_problem_statement', 'hackathon_event_page', or 'rejected_noise'. "
        "Do NOT invent metadata; use null for unknown fields. "
        "Do NOT classify a page as official merely because it is on a government domain."
    )

    for start in range(0, len(ambiguous), batch_size):
        chunk = ambiguous[start : start + batch_size]
        lines = [f"User Query: {query}\n"]
        for item in chunk:
            lines.append(
                f"[{item['index']}] URL: {item['normalized_url']}\n"
                f"Title: {item['cleaned_title']}\n"
                f"Content: {item['cleaned_content'][:900]}\n"
            )
        user_prompt = "\n".join(lines)
        try:
            resp = llm_client.invoke_structured(
                _LLMBatchResponse,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                fast=True,
                temperature=0.0,
            )
            for out_item in resp.items:
                results[out_item.index] = out_item
        except Exception as exc:
            logger.warning("Ambiguous batch LLM classification failed: %s", exc)

    return results


def run_discovery_quality_pipeline(
    raw_records: list[dict[str, Any]],
    query: str,
    llm_client: Any | None = None,
) -> tuple[list[EvaluatedCandidate], QualityAudit]:
    """Execute the full quality pipeline on raw search records and return audit stats."""
    input_count = len(raw_records)
    unique_records, duplicate_count = strict_deduplicate_records(raw_records)

    evaluated: list[EvaluatedCandidate] = []
    ambiguous: list[dict[str, Any]] = []
    extraction_failures = 0

    for idx, rec in enumerate(unique_records):
        raw_url = str(rec.get("source_url", ""))
        norm_url = rec.get("normalized_source_url") or normalize_url(raw_url)
        raw_title = str(rec.get("title", ""))
        raw_desc = str(rec.get("description", ""))

        if not norm_url:
            extraction_failures += 1
            evaluated.append(
                EvaluatedCandidate(
                    original_title=raw_title,
                    original_url=raw_url,
                    original_description=raw_desc,
                    normalized_url=raw_url,
                    cleaned_title=clean_title(raw_title, raw_desc, raw_url),
                    cleaned_content=clean_content_text(raw_desc),
                    content_hash=compute_content_hash(raw_desc),
                    classification=CandidateClassification(
                        category="rejected_noise",
                        confidence=1.0,
                        reason="Malformed or non-HTTP(S) URL.",
                        rejection_reason="invalid_url",
                    ),
                )
            )
            continue

        det_class, resolved_title, cleaned_content = classify_candidate_deterministic(
            norm_url, raw_title, raw_desc
        )
        content_hash = rec.get("content_hash") or compute_content_hash(cleaned_content)
        auth = assess_authenticity_label(norm_url)
        relevance = score_query_relevance(query, resolved_title, cleaned_content)

        if det_class is not None:
            if det_class.rejection_reason == "insufficient_extracted_content":
                extraction_failures += 1
            evaluated.append(
                EvaluatedCandidate(
                    original_title=raw_title,
                    original_url=raw_url,
                    original_description=raw_desc,
                    normalized_url=norm_url,
                    cleaned_title=resolved_title,
                    cleaned_content=cleaned_content,
                    content_hash=content_hash,
                    classification=det_class,
                    source_authenticity=auth,
                    query_relevance=relevance,
                    evidence_text=cleaned_content[:300] if det_class.category != "rejected_noise" else "",
                )
            )
        else:
            placeholder = EvaluatedCandidate(
                original_title=raw_title,
                original_url=raw_url,
                original_description=raw_desc,
                normalized_url=norm_url,
                cleaned_title=resolved_title,
                cleaned_content=cleaned_content,
                content_hash=content_hash,
                classification=CandidateClassification(
                    category="hackathon_event_page",
                    confidence=0.55,
                    reason="Ambiguous candidate defaulted to hackathon_event_page (no LLM override).",
                ),
                source_authenticity=auth,
                query_relevance=relevance,
                evidence_text=cleaned_content[:300],
            )
            evaluated.append(placeholder)
            ambiguous.append(
                {
                    "index": len(evaluated) - 1,
                    "normalized_url": norm_url,
                    "cleaned_title": resolved_title,
                    "cleaned_content": cleaned_content,
                }
            )

    llm_map = classify_ambiguous_batch(ambiguous, query=query, llm_client=llm_client)
    for idx, llm_item in llm_map.items():
        cand = evaluated[idx]
        cand.classification = CandidateClassification(
            category=llm_item.category,
            confidence=llm_item.confidence,
            reason=llm_item.reason,
            rejection_reason=llm_item.rejection_reason,
        )
        if llm_item.clean_title and llm_item.clean_title.strip().lower() not in _INVALID_TITLES:
            cand.cleaned_title = llm_item.clean_title.strip()
        cand.domain = llm_item.domain
        cand.ministry_or_organizer = llm_item.ministry_or_organizer
        if llm_item.evidence_text and llm_item.evidence_text[:25].lower() in cand.cleaned_content.lower():
            cand.evidence_text = llm_item.evidence_text

    rejection_counter: Counter[str] = Counter()
    ps_count = 0
    event_count = 0
    rejected_count = 0
    for cand in evaluated:
        if cand.classification.category == "official_problem_statement":
            ps_count += 1
        elif cand.classification.category == "hackathon_event_page":
            event_count += 1
        else:
            rejected_count += 1
            rejection_counter[cand.classification.rejection_reason or "unspecified_noise"] += 1

    audit = QualityAudit(
        input_count=input_count,
        unique_count=len(unique_records),
        duplicate_count=duplicate_count,
        rejected_count=rejected_count,
        problem_statement_count=ps_count,
        event_page_count=event_count,
        llm_processed_count=len(llm_map),
        extraction_failure_count=extraction_failures,
        rejection_counts=dict(rejection_counter),
    )
    return evaluated, audit

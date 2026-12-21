"""Discovery Intelligence V2: independent source authenticity, semantic relevance,
strict 3-way record classification, and research-to-problem evidence linking.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from hacklens.models.domain import (
    CompetitionProblemStatement,
    CompetitionVerificationStatus,
    RealWorldProblemOpportunity,
    SourceAuthenticityAssessment,
    SupportingResearchEvidence,
    SupportingSourceType,
    ThemeDiscoveryPlan,
    ThemeRelevanceAssessment,
    VerificationStatus,
    canonicalize_url,
    stable_record_id,
)
from hacklens.tools.source_registry import classify_source_provenance

_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "using",
    "based", "across", "around", "about", "solutions", "solution", "system",
    "systems", "data", "model", "models", "application", "applications",
}

_OFFICIAL_COMPETITION_HOSTS = (
    "sih.gov.in",
    "mic.gov.in",
    "innovateindia.mygov.in",
    "mygov.in",
    "unstop.com",
    "devfolio.co",
    "hackerearth.com",
    "devpost.com",
    "kaggle.com",
    "nitc.ac.in",
)

_ACADEMIC_HOSTS = (
    "arxiv.org",
    "ieee.org",
    "ieeexplore.ieee.org",
    "acm.org",
    "dl.acm.org",
    "springer.com",
    "link.springer.com",
    "sciencedirect.com",
    "nature.com",
    "neurips.cc",
    "openreview.net",
    "scholar.google.com",
    "researchgate.net",
    "academia.edu",
    "semanticscholar.org",
    "pmc.ncbi.nlm.nih.gov",
    "pubmed.ncbi.nlm.nih.gov",
    "mdpi.com",
    "wiley.com",
    "tandfonline.com",
    "frontiersin.org",
)

_ACADEMIC_PDF_MARKERS = (
    "abstract",
    "doi",
    "et al",
    "proceedings",
    "journal",
    "conference",
    "study on",
    "techniques of",
    "methodology",
    "k-anonymity",
    "l-diversity",
    "t-closeness",
    "privacy beyond",
    "citation",
    "preprint",
)

_NON_ACADEMIC_PDF_MARKERS = (
    "sih",
    "smart india hackathon",
    "guidelines",
    "brochure",
    "winners",
    "template",
    "registration",
    "problem statement",
    "prize pool",
)

_LIMITATION_FAILURE_MARKERS = (
    "cannot",
    "fails to",
    "lack of",
    "lacks",
    "vulnerable to",
    "exposure",
    "breach",
    "leakage",
    "limitation",
    "bottleneck",
    "unable to",
    "unmet need",
    "compliance gap",
    "decay",
    "risk of",
    "without violating",
    "without exposing",
)

_IMPACT_CONSEQUENCE_MARKERS = (
    "expose",
    "violat",
    "compromis",
    "penalty",
    "harm",
    "loss",
    "unauthorized",
    "delay",
    "risk",
    "leak",
    "breach",
    "privacy",
)

_EXPLAINER_NEWS_MARKERS = (
    "explained",
    "secret weapon",
    "how it works",
    "what is ",
    "simplified",
    "advantages and disadvantages",
    "guide",
    "tutorial",
    "launches ",
    "announces ",
)

_RESEARCH_ARTICLE_HOSTS = (
    "medium.com",
    "towardsdatascience.com",
    "wikipedia.org",
    "ibm.com",
    "microsoft.com",
    "learn.microsoft.com",
    "cloud.google.com",
    "aws.amazon.com",
    "huggingface.co",
    "truefoundry.com",
    "fastercapital.com",
    "strac.io",
)

_BOILERPLATE_URL_MARKERS = (
    "/submit_problem_statement",
    "/guidelines",
    "guidelines.pdf",
    "/login",
    "/register",
    "/signup",
    "/contact",
    "/about",
    "/faq",
)

_PROBLEM_SIGNAL_WORDS = (
    "problem", "challenge", "vulnerability", "risk", "leakage", "breach",
    "compliance", "audit", "latency", "bottleneck", "shortage", "gap",
    "threat", "attack", "fraud", "unauthorized", "exposure", "consent",
    "anonymization", "encryption", "federated", "confidential", "inference",
)

_COMPETITION_PS_MARKERS = (
    "problem statement",
    "hackathon",
    "innovation challenge",
    "grand challenge",
    "track",
    "bounty",
    "shortlist",
    "prize pool",
    "submission",
)

_STAKEHOLDER_TERMS = (
    "hospital", "patients", "clinicians", "doctors", "banks", "fintech",
    "regulators", "citizens", "enterprises", "developers", "students",
    "researchers", "insurers", "merchants", "users", "institutions",
)

# Thresholds separated by record category
COMPETITION_RELEVANCE_THRESHOLD = 0.18
OPPORTUNITY_RELEVANCE_THRESHOLD = 0.16
RESEARCH_RELEVANCE_THRESHOLD = 0.14


def _tokens(text: str) -> set[str]:
    return {
        t.lower()
        for t in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", text or "")
        if t.lower() not in _STOPWORDS
    }


def _stem_match(term: str, haystack: str) -> bool:
    t = term.lower().strip()
    if not t:
        return False
    if t in haystack:
        return True
    if len(t) >= 5 and t[:5] in haystack:
        return True
    return False


def assess_source_authenticity(
    url: str,
    organizer: str = "",
    competition: str = "",
) -> SourceAuthenticityAssessment:
    """Assess source authenticity independently of theme relevance."""
    host = (urlparse(url).netloc or "").lower().lstrip("www.")
    is_official, ver_status = classify_source_provenance(url)

    score = 0.25
    rationale = "Public web source without verified official competition domain."
    if any(h in host for h in ("sih.gov.in", "mic.gov.in", "innovateindia.mygov.in", "mygov.in")):
        score = 0.95
        rationale = f"Published on official Indian government portal ({host})."
    elif ".gov.in" in host or ".ac.in" in host or ".edu.in" in host:
        score = 0.90
        rationale = f"Published on verified academic/government domain ({host})."
    elif any(h in host for h in ("unstop.com", "devfolio.co", "hackerearth.com", "devpost.com", "kaggle.com")):
        score = 0.80
        rationale = f"Published on recognized competition hosting platform ({host})."
    elif any(h in host for h in _ACADEMIC_HOSTS):
        score = 0.78
        rationale = f"Published on recognized academic/research repository ({host})."
    elif "github.com" in host:
        score = 0.70
        rationale = f"Open-source code repository hosted on ({host})."
    elif is_official:
        score = 0.75
        rationale = f"Matches official source registry ({host})."

    return SourceAuthenticityAssessment(
        is_official_source=is_official,
        authenticity_score=score,
        claimed_organization=organizer or competition or host,
        verified_domain=host,
        verification_status=ver_status,
        rationale=rationale,
    )


def evaluate_theme_relevance(
    title: str,
    description: str,
    plan: ThemeDiscoveryPlan | None,
    discovered_under_domain: str = "",
    extra_text: str = "",
) -> ThemeRelevanceAssessment:
    """Evaluate content relevance independently of source authenticity.

    Official-source status never boosts theme relevance.
    Title keywords alone cannot produce high relevance without body/content support.
    """
    title_low = (title or "").lower()
    body_text = f"{description or ''} {extra_text or ''}".strip()
    body_low = body_text.lower()
    full_low = f"{title_low} {body_low}".strip()

    if plan is None:
        return ThemeRelevanceAssessment(
            theme_relevance_score=0.0,
            confidence=0.2,
            passed=False,
            explanation="No theme discovery plan available for semantic evaluation.",
        )

    theme_toks = _tokens(plan.interpretation.theme)
    concept_toks = [c.lower() for c in plan.interpretation.technical_concepts if c.strip()]
    summary_toks = _tokens(plan.interpretation.semantic_summary)
    semantic_vocab = theme_toks | summary_toks

    body_toks = _tokens(body_low)
    title_toks = _tokens(title_low)

    # 1. Semantic similarity (weighted heavily toward body/extracted content)
    body_sem_hits = sum(1 for t in semantic_vocab if _stem_match(t, body_low))
    title_sem_hits = sum(1 for t in semantic_vocab if _stem_match(t, title_low))
    sem_denom = max(1, len(semantic_vocab))
    body_sem_ratio = min(1.0, body_sem_hits / max(1, min(6, sem_denom)))
    title_sem_ratio = min(1.0, title_sem_hits / max(1, min(4, sem_denom)))
    semantic_similarity = round(
        min(1.0, 0.75 * body_sem_ratio + 0.25 * title_sem_ratio)
        if body_sem_hits > 0
        else (min(0.45, 0.55 * title_sem_ratio) if len(body_text) >= 40 else min(0.20, 0.35 * title_sem_ratio)),
        3,
    )

    # 2. Technical alignment across dynamically generated domains
    matched_domains: list[str] = []
    tech_hits = 0
    for dom in plan.domains:
        dom_terms = [
            dom.name.lower(),
            *(k.lower() for k in dom.keywords),
            *(s.lower() for s in dom.subdomains),
            *(c.lower() for c in dom.technical_concepts),
        ]
        if any(_stem_match(term, full_low) for term in dom_terms if term):
            matched_domains.append(dom.name)
            tech_hits += 1

    concept_hits = sum(1 for c in concept_toks if _stem_match(c, full_low))
    concept_ratio = concept_hits / max(1, min(6, len(concept_toks)))
    domain_ratio = len(matched_domains) / max(1, len(plan.domains))
    technical_alignment = round(min(1.0, 0.55 * concept_ratio + 0.45 * min(1.0, domain_ratio * 2.0)), 3)

    # 3. Problem-specific alignment (actual problem/challenge content vs generic portal nav)
    problem_hits = sum(1 for w in _PROBLEM_SIGNAL_WORDS if w in full_low)
    problem_alignment = round(min(1.0, problem_hits / 4.0), 3)

    # 4. Evidence quality (substantive text length + non-boilerplate)
    text_len = len(body_text)
    if text_len >= 300:
        evidence_quality = 1.0
    elif text_len >= 120:
        evidence_quality = 0.75
    elif text_len >= 40:
        evidence_quality = 0.5
    else:
        evidence_quality = 0.2

    # Combined theme relevance score (completely independent of source authenticity)
    score = round(
        min(
            1.0,
            0.38 * semantic_similarity
            + 0.32 * technical_alignment
            + 0.20 * problem_alignment
            + 0.10 * evidence_quality,
        ),
        3,
    )

    # Confidence is separate from relevance score
    agreement = sum(
        1
        for x in (semantic_similarity, technical_alignment, problem_alignment)
        if x >= 0.2
    )
    confidence = round(min(1.0, 0.30 + 0.20 * evidence_quality + 0.16 * agreement), 3)

    direct_domain: str | None = None
    cross_domains: list[str] = []
    if discovered_under_domain and discovered_under_domain in matched_domains:
        direct_domain = discovered_under_domain
        cross_domains = [d for d in matched_domains if d != discovered_under_domain]
    else:
        cross_domains = list(matched_domains)

    passed = score >= RESEARCH_RELEVANCE_THRESHOLD and len(body_toks | title_toks) >= 4
    explanation = (
        f"Semantic={semantic_similarity:.2f}, Technical={technical_alignment:.2f}, "
        f"ProblemSignal={problem_alignment:.2f}, Quality={evidence_quality:.2f}; "
        f"matched_domains={matched_domains or ['none']}."
    )
    return ThemeRelevanceAssessment(
        theme_relevance_score=score,
        confidence=confidence,
        semantic_similarity=semantic_similarity,
        problem_alignment=problem_alignment,
        technical_alignment=technical_alignment,
        evidence_quality=evidence_quality,
        matched_domains=matched_domains,
        direct_domain=direct_domain,
        cross_domains=cross_domains,
        passed=passed,
        explanation=explanation,
    )


def _is_academic_research_source(url: str, title: str, combined_low: str) -> bool:
    """Detect academic papers via repository provenance, .edu domains, and paper metadata (not every PDF)."""
    host = (urlparse(url).netloc or "").lower()
    path = (urlparse(url).path or "").lower()
    if any(h in host for h in _ACADEMIC_HOSTS):
        return True
    is_edu = host.endswith(".edu") or ".edu." in host or host.endswith(".ac.in") or ".ac." in host
    is_pdf = path.endswith(".pdf") or ".pdf" in path
    has_non_acad_pdf = any(m in combined_low or m in path for m in _NON_ACADEMIC_PDF_MARKERS)
    if has_non_acad_pdf:
        return False
    acad_hits = sum(1 for m in _ACADEMIC_PDF_MARKERS if m in combined_low)
    if is_edu and (is_pdf or acad_hits >= 1 or any(seg in path for seg in ("/paper", "/pub", "/research", "/~"))):
        return True
    if is_pdf and acad_hits >= 2:
        return True
    return False


def _is_news_explainer_or_tutorial(url: str, title: str, combined_low: str) -> bool:
    """Detect news explainers, product announcements, and tutorials that belong in SupportingResearchEvidence."""
    host = (urlparse(url).netloc or "").lower()
    path = (urlparse(url).path or "").lower()
    title_low = title.lower()
    if any(m in title_low for m in _EXPLAINER_NEWS_MARKERS):
        return True
    if any(seg in path for seg in ("/news/", "/press/", "/announcement", "/explainer")):
        return True
    if "news" in host and not any(m in combined_low for m in ("unmet need", "documented failure", "hospital", "patients")):
        return True
    return False


_VENDOR_PRODUCT_HOSTS = (
    "sherpa.ai",
    "iterate.ai",
    "gotrust.tech",
    "ethyca.com",
    "k2view.com",
    "dataversity.net",
    "truefoundry.com",
    "strac.io",
)


def _is_non_challenge_profile_or_event(url: str, title: str, combined_low: str) -> tuple[bool, str]:
    """Detect user profiles, university faculty/student pages, and non-technical MyGov events."""
    host = (urlparse(url).netloc or "").lower()
    path = (urlparse(url).path or "").lower()
    if "devfolio.co" in host and path.startswith("/@"):
        return True, f"Rejected Devfolio user profile page ({url})."
    if any(seg in path for seg in ("/faculty/", "/students/", "/achievements", "/people/", "/staff/", "/profile/")):
        return True, f"Rejected institutional profile/achievements page ({url})."
    if "/ppc-" in path or "pariksha pe charcha" in combined_low:
        return True, f"Rejected non-technical government event page ({url})."
    if (".ac.in" in host or ".edu" in host) and any(
        k in combined_low for k in ("faculty of ", "associate professor", "assistant professor", "student achievements")
    ) and "hackathon" not in combined_low and "problem statement" not in combined_low:
        return True, f"Rejected university faculty/student directory page ({url})."
    return False, ""


def _is_vendor_product_or_glossary(url: str, title: str, combined_low: str) -> tuple[bool, SupportingSourceType]:
    """Detect glossary definitions and commercial vendor product pages -> SupportingResearchEvidence."""
    host = (urlparse(url).netloc or "").lower()
    path = (urlparse(url).path or "").lower()
    title_low = title.lower()
    if any(seg in path for seg in ("/glossary", "/ai-glossary")) or title_low.startswith("what is "):
        return True, SupportingSourceType.GLOSSARY
    if any(h in host for h in _VENDOR_PRODUCT_HOSTS):
        return True, SupportingSourceType.EXISTING_PRODUCT
    if any(
        m in combined_low
        for m in ("book a demo", "request a demo", "our platform", "enterprise solution", "pricing", "platform for privacy-preserving")
    ):
        return True, SupportingSourceType.EXISTING_PRODUCT
    return False, SupportingSourceType.TECHNICAL_ARTICLE


def _infer_supporting_source_type(url: str, title: str, text: str) -> SupportingSourceType:
    host = (urlparse(url).netloc or "").lower()
    low = f"{url} {title} {text[:500]}".lower()
    if "github.com" in host or "gitlab.com" in host:
        return SupportingSourceType.GITHUB_REPOSITORY
    if _is_academic_research_source(url, title, low):
        return SupportingSourceType.ACADEMIC_PAPER
    is_vpg, vpg_type = _is_vendor_product_or_glossary(url, title, low)
    if is_vpg:
        return vpg_type
    if "devfolio.co/projects/" in url.lower() or "devpost.com/software/" in url.lower():
        return SupportingSourceType.PROJECT_SHOWCASE
    if any(k in low for k in ("report", "whitepaper", "survey", "benchmark")):
        return SupportingSourceType.RESEARCH_REPORT
    if any(k in low for k in ("product", "platform", "pricing", "enterprise solution")):
        return SupportingSourceType.EXISTING_PRODUCT
    return SupportingSourceType.TECHNICAL_ARTICLE


_COMMENTARY_HOSTS = (
    "reddit.com",
    "quora.com",
    "scribd.com",
    "sarkariyojana.com",
    "bestprojectideas.com",
    "scholarshipstatuscheck.com",
    "jagranjosh.com",
    "shiksha.com",
    "geeksforgeeks.org",
    "youtube.com",
    "youtu.be",
)


def determine_publication_tier(url: str) -> str:
    """Distinguish official organizer publications from recognized third-party platforms."""
    host = (urlparse(url).netloc or "").lower().lstrip("www.")
    if any(
        h in host
        for h in (
            "sih.gov.in",
            "mic.gov.in",
            "innovateindia.mygov.in",
            "mygov.in",
            "meity.gov.in",
            "dst.gov.in",
            "startupindia.gov.in",
        )
    ) or host.endswith((".gov.in", ".ac.in", ".edu.in")):
        return "official_organizer"
    if any(h in host for h in ("devfolio.co", "unstop.com", "hackerearth.com", "devpost.com", "kaggle.com")):
        return "recognized_platform"
    if host:
        return "secondary_commentary"
    return "unverified"


def extract_competition_year(url: str, title: str, text: str) -> str | None:
    """Extract competition year (e.g. 2023-2028) from URL, title, or description."""
    combined = f"{title} {url} {text[:400]}"
    m = re.search(r"(?<!\d)(202[0-8])(?!\d)", combined)
    if m:
        return m.group(1)
    m_sih = re.search(r"sih(2[0-8])\d{2,}(?!\d)", combined, re.IGNORECASE)
    if m_sih:
        return f"20{m_sih.group(1)}"
    return None


def _is_generic_announcement_without_ps(url: str, title: str, combined_low: str) -> bool:
    """Reject generic competition announcements/registration pages lacking problem descriptions."""
    ann_markers = (
        "register now",
        "registration open",
        "registrations are open",
        "dates announced",
        "apply now",
        "how to register",
        "call for participants",
    )
    has_ann = any(m in combined_low for m in ann_markers)
    has_ps_substance = any(
        k in combined_low
        for k in (
            "problem statement",
            "build ",
            "develop ",
            "design ",
            "solution",
            "track",
            "bounty",
            "challenge:",
            "encrypted",
            "federated",
            "privacy",
            "anonymization",
        )
    )
    return has_ann and not has_ps_substance


def verify_competition_problem_statement(cps: CompetitionProblemStatement) -> CompetitionProblemStatement:
    """Populate V4.1 structural verification, independent problem_quality, and publication tier."""
    tier = determine_publication_tier(cps.original_source_url)
    year = extract_competition_year(cps.original_source_url, cps.title, cps.description)
    cps.publication_tier = tier
    cps.competition_year = year
    if not cps.theme_or_track and cps.matched_domains:
        cps.theme_or_track = cps.matched_domains[0]
    if cps.description and not cps.evidence_excerpts:
        cps.evidence_excerpts = [cps.description[:280]]

    # Third-party platforms are NEVER labeled official_organizer
    if tier == "official_organizer":
        cps.verification_status = VerificationStatus.OFFICIAL_VERIFIED
    elif tier == "recognized_platform":
        cps.verification_status = VerificationStatus.SECONDARY_REFERENCE
    else:
        cps.verification_status = VerificationStatus.UNVERIFIED

    # Independent problem_quality (never boosted by source_authenticity)
    desc_low = f"{cps.title} {cps.description}".lower()
    desc_len = len(cps.description.strip())
    len_score = 1.0 if desc_len >= 180 else (0.7 if desc_len >= 70 else (0.4 if desc_len >= 35 else 0.1))
    detail_markers = (
        "problem statement",
        "objective",
        "deliverable",
        "evaluation",
        "build ",
        "develop ",
        "design ",
        "solution",
        "offline",
        "architecture",
        "dataset",
        "track",
        "challenge",
    )
    detail_hits = sum(1 for m in detail_markers if m in desc_low)
    detail_score = min(1.0, detail_hits / 3.0)
    cps.problem_quality = round(min(1.0, 0.55 * len_score + 0.45 * detail_score), 3)

    has_min_substance = desc_len >= 35 and len(cps.title.strip()) >= 8
    if not has_min_substance or cps.problem_quality < 0.25 or tier not in ("official_organizer", "recognized_platform"):
        cps.competition_verification_status = CompetitionVerificationStatus.REQUIRES_HUMAN_REVIEW.value
        cps.verified_problem_statement = False
    elif cps.problem_quality >= 0.48 and (detail_hits >= 2 or "problem statement" in desc_low or "/ps" in cps.original_source_url.lower()):
        cps.competition_verification_status = CompetitionVerificationStatus.VERIFIED_PROBLEM_STATEMENT.value
        cps.verified_problem_statement = bool(cps.theme_relevance_score >= COMPETITION_RELEVANCE_THRESHOLD)
    else:
        cps.competition_verification_status = CompetitionVerificationStatus.VERIFIED_CHALLENGE_OR_TRACK.value
        cps.verified_problem_statement = bool(cps.theme_relevance_score >= COMPETITION_RELEVANCE_THRESHOLD)
    return cps


def is_provisional_opportunity_candidate(
    title: str,
    description: str,
    source_url: str,
    rel: ThemeRelevanceAssessment,
) -> bool:
    """Stage A screening: identify incomplete-snippet records worth Stage B full-content fetch."""
    if rel.theme_relevance_score < OPPORTUNITY_RELEVANCE_THRESHOLD:
        return False
    combined_low = f"{title} {description}".lower()
    if _is_competition_commentary_or_aggregator(source_url, title, combined_low):
        return False
    if _is_academic_research_source(source_url, title, combined_low):
        return False
    if _is_news_explainer_or_tutorial(source_url, title, combined_low):
        return False
    has_unmet = any(m in combined_low for m in _LIMITATION_FAILURE_MARKERS)
    has_stakeholder = any(s in combined_low for s in _STAKEHOLDER_TERMS)
    return has_unmet and not has_stakeholder


def _is_generic_portal_boilerplate(url: str, title: str, text: str) -> bool:
    low_url = url.lower()
    low_title = title.lower().strip()
    if any(m in low_url for m in _BOILERPLATE_URL_MARKERS):
        return True
    if low_title in {"smart india hackathon", "innovate india", "home", "hackathons"} and len(text) < 250:
        return True
    return False


def _is_competition_commentary_or_aggregator(url: str, title: str, combined_low: str) -> bool:
    """Detect third-party commentary, listicles, Q&A threads, or mirrors discussing an existing competition."""
    host = (urlparse(url).netloc or "").lower()
    is_official_host = any(h in host for h in _OFFICIAL_COMPETITION_HOSTS) or ".ac.in" in host or ".edu.in" in host
    if is_official_host:
        return False
    if any(h in host for h in _COMMENTARY_HOSTS):
        return True
    if re.search(
        r"\b(smart india hackathon|sih\s*20\d{2}|sih\d{4,5}|top\s+\d+\s+.*problem statements|registration,\s*dates|need guidance on)\b",
        f"{title.lower()} {combined_low[:500]}",
    ):
        return True
    return False


def classify_discovery_record(
    *,
    run_id: str,
    title: str,
    description: str,
    source_url: str,
    organizer: str,
    competition: str,
    publication_date: str | None,
    plan: ThemeDiscoveryPlan | None,
    discovered_under_domain: str = "",
    discovery_query_strategy: str = "",
    extracted_text: str = "",
    deduplication_key: str = "",
) -> tuple[
    CompetitionProblemStatement | RealWorldProblemOpportunity | SupportingResearchEvidence | None,
    ThemeRelevanceAssessment,
    SourceAuthenticityAssessment,
    str,
]:
    """Classify a candidate into CompetitionProblemStatement, RealWorldProblemOpportunity,
    SupportingResearchEvidence, or reject (None) with explicit explanation.
    """
    auth = assess_source_authenticity(source_url, organizer=organizer, competition=competition)
    rel = evaluate_theme_relevance(
        title=title,
        description=description,
        plan=plan,
        discovered_under_domain=discovered_under_domain,
        extra_text=extracted_text,
    )

    host = (urlparse(source_url).netloc or "").lower()
    path = (urlparse(source_url).path or "").lower()
    canon_url = canonicalize_url(source_url)
    combined_low = f"{title} {description} {extracted_text[:2000]}".lower()

    if _is_generic_portal_boilerplate(source_url, title, description):
        reason = f"Rejected: generic competition portal/navigation page ({source_url})."
        return None, rel, auth, reason

    is_non_chal, non_chal_reason = _is_non_challenge_profile_or_event(source_url, title, combined_low)
    if is_non_chal:
        return None, rel, auth, non_chal_reason

    if len(title.strip()) < 8 or len((description or extracted_text).strip()) < 20:
        reason = "Rejected: insufficient title or description content."
        return None, rel, auth, reason

    # 1. Supporting research sources (academic papers/PDFs, GitHub repos, showcases, vendor products, glossaries, blogs)
    is_showcase = "devfolio.co/projects/" in source_url.lower() or "devpost.com/software/" in source_url.lower()
    is_academic_or_repo = "github.com" in host or _is_academic_research_source(source_url, title, combined_low)
    is_vpg, _ = _is_vendor_product_or_glossary(source_url, title, combined_low)
    is_blog_or_article = any(h in host for h in _RESEARCH_ARTICLE_HOSTS) or any(
        seg in path for seg in ("/blog", "/guides", "/glossary", "/tutorial", "/docs", "/article")
    )

    if is_showcase or is_academic_or_repo or is_vpg or is_blog_or_article:
        if rel.theme_relevance_score < RESEARCH_RELEVANCE_THRESHOLD:
            reason = (
                f"Rejected research source: off-theme "
                f"(score {rel.theme_relevance_score:.2f} < {RESEARCH_RELEVANCE_THRESHOLD:.2f}). {rel.explanation}"
            )
            return None, rel, auth, reason
        src_type = _infer_supporting_source_type(source_url, title, combined_low)
        ev_id = stable_record_id("sre", run_id, "supporting_research_evidence", canon_url, deduplication_key)
        ev = SupportingResearchEvidence(
            evidence_id=ev_id,
            run_id=run_id,
            title=title,
            source_url=source_url,
            canonical_url=canon_url,
            source_type=src_type,
            extracted_findings=(extracted_text[:600] or description)[:600],
            related_domains=rel.matched_domains,
            relevance_score=rel.theme_relevance_score,
            confidence=rel.confidence,
            retrieval_metadata={
                "discovered_under_domain": discovered_under_domain,
                "query_strategy": discovery_query_strategy,
                "host": host,
            },
            relevance_explanation=f"Accepted as {src_type.value}: {rel.explanation}",
            deduplication_key=deduplication_key,
        )
        return ev, rel, auth, ev.relevance_explanation

    # 2. Official / recognized competition problem statements
    is_comp_host = any(h in host for h in _OFFICIAL_COMPETITION_HOSTS) or ".ac.in" in host or ".edu.in" in host
    has_comp_marker = any(m in combined_low for m in _COMPETITION_PS_MARKERS) or any(
        seg in path for seg in ("/ps", "/problem", "/challenge", "/hackathon", "/track")
    )
    if is_comp_host and has_comp_marker:
        if _is_generic_announcement_without_ps(source_url, title, combined_low):
            reason = "Rejected generic competition announcement/registration page without problem description."
            return None, rel, auth, reason
        if rel.theme_relevance_score < COMPETITION_RELEVANCE_THRESHOLD:
            reason = (
                f"Rejected official competition page: off-theme "
                f"(score {rel.theme_relevance_score:.2f} < {COMPETITION_RELEVANCE_THRESHOLD:.2f}). {rel.explanation}"
            )
            return None, rel, auth, reason
        cps_id = stable_record_id("cps", run_id, "competition_problem_statement", canon_url, deduplication_key)
        cps = CompetitionProblemStatement(
            problem_id=cps_id,
            run_id=run_id,
            title=title,
            description=description or extracted_text[:1500],
            organizer=organizer or auth.claimed_organization,
            competition_name=competition,
            original_source_url=source_url,
            canonical_url=canon_url,
            publication_date=publication_date,
            source_authenticity=auth,
            theme_relevance_score=rel.theme_relevance_score,
            confidence=rel.confidence,
            verification_status=auth.verification_status,
            matched_domains=rel.matched_domains,
            direct_domain=rel.direct_domain,
            cross_domains=rel.cross_domains,
            relevance_explanation=f"Accepted competition problem statement: {rel.explanation}",
            deduplication_key=deduplication_key,
        )
        verify_competition_problem_statement(cps)
        return cps, rel, auth, cps.relevance_explanation

    # 3. Competition commentary / aggregators / forums -> SupportingResearchEvidence (never RealWorldProblemOpportunity)
    if _is_competition_commentary_or_aggregator(source_url, title, combined_low):
        if rel.theme_relevance_score < RESEARCH_RELEVANCE_THRESHOLD or (
            "registration" in combined_low and "dates" in combined_low and rel.problem_alignment < 0.25
        ):
            reason = (
                f"Rejected competition commentary/aggregator: insufficient technical problem substance "
                f"(score {rel.theme_relevance_score:.2f}). {rel.explanation}"
            )
            return None, rel, auth, reason
        src_type = SupportingSourceType.RESEARCH_REPORT if "pdf" in combined_low else SupportingSourceType.TECHNICAL_ARTICLE
        ev_id = stable_record_id("sre", run_id, "supporting_research_evidence", canon_url, deduplication_key)
        ev = SupportingResearchEvidence(
            evidence_id=ev_id,
            run_id=run_id,
            title=title,
            source_url=source_url,
            canonical_url=canon_url,
            source_type=src_type,
            extracted_findings=(extracted_text[:600] or description)[:600],
            related_domains=rel.matched_domains,
            relevance_score=rel.theme_relevance_score,
            confidence=rel.confidence,
            retrieval_metadata={
                "discovered_under_domain": discovered_under_domain,
                "query_strategy": discovery_query_strategy,
                "host": host,
                "classification_note": "competition_commentary_linked_as_evidence",
            },
            relevance_explanation=(
                f"Classified as supporting evidence (competition commentary/reference, not independent opportunity): "
                f"{rel.explanation}"
            ),
            deduplication_key=deduplication_key,
        )
        return ev, rel, auth, ev.relevance_explanation

    # 4. News explainers / tutorials / announcements -> SupportingResearchEvidence unless concrete unmet failure
    if _is_news_explainer_or_tutorial(source_url, title, combined_low):
        if rel.theme_relevance_score < RESEARCH_RELEVANCE_THRESHOLD:
            reason = f"Rejected explainer/news article: off-theme ({rel.theme_relevance_score:.2f})."
            return None, rel, auth, reason
        ev_id = stable_record_id("sre", run_id, "supporting_research_evidence", canon_url, deduplication_key)
        ev = SupportingResearchEvidence(
            evidence_id=ev_id,
            run_id=run_id,
            title=title,
            source_url=source_url,
            canonical_url=canon_url,
            source_type=SupportingSourceType.TECHNICAL_ARTICLE,
            extracted_findings=(extracted_text[:600] or description)[:600],
            related_domains=rel.matched_domains,
            relevance_score=rel.theme_relevance_score,
            confidence=rel.confidence,
            retrieval_metadata={
                "discovered_under_domain": discovered_under_domain,
                "query_strategy": discovery_query_strategy,
                "host": host,
                "classification_note": "news_explainer_or_tutorial",
            },
            relevance_explanation=(
                f"Classified as supporting evidence (news explainer/tutorial, not standalone opportunity): {rel.explanation}"
            ),
            deduplication_key=deduplication_key,
        )
        return ev, rel, auth, ev.relevance_explanation

    # 5. Strict Real-World Problem Opportunities (unmet need/failure + stakeholder + consequence + evidence)
    has_unmet_need = any(m in combined_low for m in _LIMITATION_FAILURE_MARKERS)
    has_impact = any(m in combined_low for m in _IMPACT_CONSEQUENCE_MARKERS)
    stakeholders = [s for s in _STAKEHOLDER_TERMS if s in combined_low][:5]
    has_evidence_substance = len((description or extracted_text).strip()) >= 40
    if (
        has_unmet_need
        and has_impact
        and stakeholders
        and has_evidence_substance
        and rel.theme_relevance_score >= OPPORTUNITY_RELEVANCE_THRESHOLD
    ):
        opp_id = stable_record_id("opp", run_id, "real_world_opportunity", canon_url, deduplication_key)
        opp = RealWorldProblemOpportunity(
            opportunity_id=opp_id,
            run_id=run_id,
            title=title,
            problem_description=description or extracted_text[:1500],
            affected_stakeholders=stakeholders,
            real_world_context=f"Identified via {discovery_query_strategy or 'web research'} ({host}).",
            evidence=[source_url],
            potential_solution_directions=[
                f"Develop privacy-preserving workflow targeting {d}."
                for d in (rel.matched_domains[:2] or ["secure AI deployment"])
            ],
            original_source_url=source_url,
            canonical_url=canon_url,
            source_authenticity=auth,
            theme_relevance_score=rel.theme_relevance_score,
            confidence=rel.confidence,
            matched_domains=rel.matched_domains,
            direct_domain=rel.direct_domain,
            cross_domains=rel.cross_domains,
            relevance_explanation=(
                f"Accepted as real-world problem opportunity (stakeholders={stakeholders}, "
                f"unmet_need=True, impact=True): {rel.explanation}"
            ),
            deduplication_key=deduplication_key,
        )
        return opp, rel, auth, opp.relevance_explanation

    if rel.theme_relevance_score >= RESEARCH_RELEVANCE_THRESHOLD:
        src_type = _infer_supporting_source_type(source_url, title, combined_low)
        ev_id = stable_record_id("sre", run_id, "supporting_research_evidence", canon_url, deduplication_key)
        ev = SupportingResearchEvidence(
            evidence_id=ev_id,
            run_id=run_id,
            title=title,
            source_url=source_url,
            canonical_url=canon_url,
            source_type=src_type,
            extracted_findings=(extracted_text[:600] or description)[:600],
            related_domains=rel.matched_domains,
            relevance_score=rel.theme_relevance_score,
            confidence=rel.confidence,
            retrieval_metadata={
                "discovered_under_domain": discovered_under_domain,
                "query_strategy": discovery_query_strategy,
                "host": host,
            },
            relevance_explanation=f"Accepted as supporting research ({src_type.value}; insufficient unmet-need/impact for opportunity): {rel.explanation}",
            deduplication_key=deduplication_key,
        )
        return ev, rel, auth, ev.relevance_explanation

    reason = (
        f"Rejected: low theme relevance "
        f"(score {rel.theme_relevance_score:.2f} < {RESEARCH_RELEVANCE_THRESHOLD:.2f}). {rel.explanation}"
    )
    return None, rel, auth, reason


def link_research_evidence(
    problems: list[CompetitionProblemStatement],
    opportunities: list[RealWorldProblemOpportunity],
    evidence_items: list[SupportingResearchEvidence],
) -> None:
    """Link supporting research evidence to relevant problems and opportunities."""
    targets: list[tuple[str, set[str], set[str], list[str]]] = []
    for p in problems:
        targets.append(
            (
                p.problem_id,
                set(p.matched_domains),
                _tokens(f"{p.title} {p.description}"),
                p.supporting_evidence,
            )
        )
    for o in opportunities:
        targets.append(
            (
                o.opportunity_id,
                set(o.matched_domains),
                _tokens(f"{o.title} {o.problem_description}"),
                o.evidence,
            )
        )

    for ev in evidence_items:
        ev_domains = set(ev.related_domains)
        ev_toks = _tokens(f"{ev.title} {ev.extracted_findings}")
        for target_id, t_domains, t_toks, ref_list in targets:
            domain_overlap = bool(ev_domains & t_domains)
            token_overlap = len(ev_toks & t_toks) >= 2
            if domain_overlap or token_overlap:
                if target_id not in ev.related_problem_ids:
                    ev.related_problem_ids.append(target_id)
                if ev.evidence_id not in ref_list:
                    ref_list.append(ev.evidence_id)


def deduplicate_semantic_records(
    records: list[dict[str, Any]],
    *,
    url_field: str,
    text_fields: tuple[str, ...],
    similarity_threshold: float = 0.55,
) -> tuple[list[dict[str, Any]], int]:
    """Two-level deduplication: exact URL/key + semantic token Jaccard, preserving multi-source URLs."""
    kept: list[dict[str, Any]] = []
    kept_tokens: list[set[str]] = []
    seen_urls: set[str] = set()
    seen_keys: set[str] = set()
    removed = 0

    for item in records:
        url = str(item.get(url_field, "")).strip()
        canon = str(item.get("canonical_url") or canonicalize_url(url)).strip()
        key = str(item.get("deduplication_key", "")).strip()
        if canon and canon in seen_urls:
            removed += 1
            continue
        if key and key in seen_keys:
            removed += 1
            continue

        toks = _tokens(" ".join(str(item.get(f, "")) for f in text_fields))
        merged_into_idx: int | None = None
        if len(toks) >= 5:
            for idx, prev_toks in enumerate(kept_tokens):
                union = toks | prev_toks
                if not union:
                    continue
                jaccard = len(toks & prev_toks) / len(union)
                if jaccard >= similarity_threshold:
                    merged_into_idx = idx
                    break

        if merged_into_idx is not None:
            removed += 1
            target = kept[merged_into_idx]
            add_urls = list(target.get("additional_source_urls", []))
            if url and url != target.get(url_field) and url not in add_urls:
                add_urls.append(url)
                target["additional_source_urls"] = add_urls
            if "evidence" in target and url and url not in target["evidence"]:
                target["evidence"].append(url)
            continue

        if canon:
            seen_urls.add(canon)
        if key:
            seen_keys.add(key)
        kept.append(item)
        kept_tokens.append(toks)

    return kept, removed


def compute_discovery_quality_metrics(
    *,
    raw_count: int,
    duplicates_removed: int,
    cps_list: list[CompetitionProblemStatement],
    opp_list: list[RealWorldProblemOpportunity],
    ev_list: list[SupportingResearchEvidence],
    executed_query_specs: list[dict[str, Any]],
    all_domains: list[str],
    all_strategies: tuple[str, ...],
    review_queue: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute V4 discovery quality, verification, provenance, diversity, and relationship metrics."""
    records_per_provider: dict[str, int] = {}
    records_per_origin_label: dict[str, int] = {}
    records_per_strategy: dict[str, int] = {}
    searched_domains: set[str] = set()
    used_providers: set[str] = set()
    used_origin_labels: set[str] = set()
    used_strategies: set[str] = set()

    for q in executed_query_specs:
        d = q.get("domain_name", "")
        s = q.get("source_id", "")
        st = q.get("search_strategy", "")
        cnt = int(q.get("result_count", 0))
        if d:
            searched_domains.add(d)
        if s:
            used_origin_labels.add(s)
            records_per_origin_label[s] = records_per_origin_label.get(s, 0) + cnt
            if s != "semantic_replan":
                used_providers.add(s)
                records_per_provider[s] = records_per_provider.get(s, 0) + cnt
        if st:
            used_strategies.add(st)
            records_per_strategy[st] = records_per_strategy.get(st, 0) + cnt

    source_domains: set[str] = set()
    for rec_url in (
        [c.original_source_url for c in cps_list]
        + [o.original_source_url for o in opp_list]
        + [e.source_url for e in ev_list]
    ):
        h = (urlparse(rec_url).netloc or "").lower().lstrip("www.")
        if h:
            source_domains.add(h)

    confidences = (
        [c.confidence for c in cps_list]
        + [o.confidence for o in opp_list]
        + [e.confidence for e in ev_list]
    )
    relevances = (
        [c.theme_relevance_score for c in cps_list]
        + [o.theme_relevance_score for o in opp_list]
        + [e.relevance_score for e in ev_list]
    )
    auth_scores = [c.source_authenticity.authenticity_score for c in cps_list] + [
        o.source_authenticity.authenticity_score for o in opp_list
    ]
    evidence_to_target_links = sum(len(e.related_problem_ids) for e in ev_list)

    year_dist: dict[str, int] = {}
    tier_dist: dict[str, int] = {}
    ver_dist: dict[str, int] = {}
    comp_ver_dist: dict[str, int] = {}
    verified_cps = 0
    verified_detailed_ps = 0
    verified_challenge_track = 0
    comp_human_review = 0
    for c in cps_list:
        yr = c.competition_year or "unknown"
        year_dist[yr] = year_dist.get(yr, 0) + 1
        tier_dist[c.publication_tier] = tier_dist.get(c.publication_tier, 0) + 1
        ver_dist[c.verification_status.value] = ver_dist.get(c.verification_status.value, 0) + 1
        comp_ver_dist[c.competition_verification_status] = (
            comp_ver_dist.get(c.competition_verification_status, 0) + 1
        )
        if c.verified_problem_statement:
            verified_cps += 1
        if c.competition_verification_status == CompetitionVerificationStatus.VERIFIED_PROBLEM_STATEMENT.value:
            verified_detailed_ps += 1
        elif c.competition_verification_status == CompetitionVerificationStatus.VERIFIED_CHALLENGE_OR_TRACK.value:
            verified_challenge_track += 1
        elif c.competition_verification_status == CompetitionVerificationStatus.REQUIRES_HUMAN_REVIEW.value:
            comp_human_review += 1

    unique_competitions = sorted({c.competition_name for c in cps_list if c.competition_name})
    unique_organizers = sorted({c.organizer for c in cps_list if c.organizer})

    def _dist(vals: list[float]) -> dict[str, Any]:
        if not vals:
            return {"min": 0.0, "avg": 0.0, "max": 0.0, "high_ge_0_6": 0, "medium_0_3_to_0_6": 0, "low_lt_0_3": 0}
        return {
            "min": round(min(vals), 3),
            "avg": round(sum(vals) / len(vals), 3),
            "max": round(max(vals), 3),
            "high_ge_0_6": sum(1 for v in vals if v >= 0.6),
            "medium_0_3_to_0_6": sum(1 for v in vals if 0.3 <= v < 0.6),
            "low_lt_0_3": sum(1 for v in vals if v < 0.3),
        }

    return {
        "unique_records": {
            "competition_problem_statements": len(cps_list),
            "real_world_opportunities": len(opp_list),
            "supporting_research_evidence": len(ev_list),
            "total": len(cps_list) + len(opp_list) + len(ev_list),
        },
        "unique_competition_problem_statements": len(cps_list),
        "verified_competition_problem_statements": verified_cps,
        "verified_detailed_problem_statements": verified_detailed_ps,
        "verified_challenge_or_track_records": verified_challenge_track,
        "competition_requires_human_review": comp_human_review,
        "competition_verification_distribution": comp_ver_dist,
        "unique_competitions": unique_competitions,
        "unique_organizers": unique_organizers,
        "unique_real_world_opportunities": len(opp_list),
        "supporting_research_evidence": len(ev_list),
        "evidence_to_target_links": evidence_to_target_links,
        "duplicate_rate": round(duplicates_removed / max(1, raw_count), 3),
        "query_efficiency": round(verified_cps / max(1, len(executed_query_specs)), 3),
        "unique_source_providers": sorted(used_providers),
        "source_diversity": len(used_providers),
        "query_origin_labels": sorted(used_origin_labels),
        "unique_source_domains": sorted(source_domains),
        "source_domain_diversity": len(source_domains),
        "search_strategy_diversity": len(used_strategies),
        "domain_diversity": len(searched_domains),
        "competition_year_distribution": year_dist,
        "publication_tier_distribution": tier_dist,
        "verification_status_distribution": ver_dist,
        "authenticity_distribution": _dist(auth_scores),
        "records_per_source": records_per_provider,
        "records_per_origin_label": records_per_origin_label,
        "records_per_strategy": records_per_strategy,
        "classification_confidence_distribution": _dist(confidences),
        "relevance_distribution": _dist(relevances),
        "classification_review_queue_count": len(review_queue or []),
        "unsearched_domains": [d for d in all_domains if d not in searched_domains],
        "unsearched_strategies": [s for s in all_strategies if s not in used_strategies],
    }

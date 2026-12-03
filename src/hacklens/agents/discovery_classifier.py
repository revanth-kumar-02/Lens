"""Discovery Intelligence V2: independent source authenticity, semantic relevance,
strict 3-way record classification, and research-to-problem evidence linking.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from hacklens.models.domain import (
    CompetitionProblemStatement,
    RealWorldProblemOpportunity,
    SourceAuthenticityAssessment,
    SupportingResearchEvidence,
    SupportingSourceType,
    ThemeDiscoveryPlan,
    ThemeRelevanceAssessment,
    VerificationStatus,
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


def _infer_supporting_source_type(url: str, title: str, text: str) -> SupportingSourceType:
    host = (urlparse(url).netloc or "").lower()
    low = f"{url} {title} {text[:500]}".lower()
    if "github.com" in host or "gitlab.com" in host:
        return SupportingSourceType.GITHUB_REPOSITORY
    if any(h in host for h in _ACADEMIC_HOSTS) or ".pdf" in url.lower() and "paper" in low:
        return SupportingSourceType.ACADEMIC_PAPER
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
    combined_low = f"{title} {description} {extracted_text[:2000]}".lower()

    if _is_generic_portal_boilerplate(source_url, title, description):
        reason = f"Rejected: generic competition portal/navigation page ({source_url})."
        return None, rel, auth, reason

    if len(title.strip()) < 8 or len((description or extracted_text).strip()) < 20:
        reason = "Rejected: insufficient title or description content."
        return None, rel, auth, reason

    # 1. Supporting research sources (academic papers, GitHub repos, project showcases, tech blogs)
    is_showcase = "devfolio.co/projects/" in source_url.lower() or "devpost.com/software/" in source_url.lower()
    is_academic_or_repo = "github.com" in host or any(h in host for h in _ACADEMIC_HOSTS)
    is_blog_or_article = any(h in host for h in _RESEARCH_ARTICLE_HOSTS) or any(
        seg in path for seg in ("/blog", "/guides", "/glossary", "/tutorial", "/docs", "/article")
    )

    if is_showcase or is_academic_or_repo or is_blog_or_article:
        if rel.theme_relevance_score < RESEARCH_RELEVANCE_THRESHOLD:
            reason = (
                f"Rejected research source: off-theme "
                f"(score {rel.theme_relevance_score:.2f} < {RESEARCH_RELEVANCE_THRESHOLD:.2f}). {rel.explanation}"
            )
            return None, rel, auth, reason
        src_type = _infer_supporting_source_type(source_url, title, combined_low)
        ev = SupportingResearchEvidence(
            run_id=run_id,
            title=title,
            source_url=source_url,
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
        if rel.theme_relevance_score < COMPETITION_RELEVANCE_THRESHOLD:
            reason = (
                f"Rejected official competition page: off-theme "
                f"(score {rel.theme_relevance_score:.2f} < {COMPETITION_RELEVANCE_THRESHOLD:.2f}). {rel.explanation}"
            )
            return None, rel, auth, reason
        cps = CompetitionProblemStatement(
            run_id=run_id,
            title=title,
            description=description or extracted_text[:1500],
            organizer=organizer or auth.claimed_organization,
            competition_name=competition,
            original_source_url=source_url,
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
        ev = SupportingResearchEvidence(
            run_id=run_id,
            title=title,
            source_url=source_url,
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

    # 4. Strict Real-World Problem Opportunities (requires distinct problem, stakeholder, unmet need, evidence)
    has_problem_signal = rel.problem_alignment >= 0.25 or any(
        w in combined_low for w in ("problem", "challenge", "risk", "leakage", "compliance", "breach", "gap", "limitation", "unmet")
    )
    stakeholders = [s for s in _STAKEHOLDER_TERMS if s in combined_low][:5]
    has_evidence_substance = len((description or extracted_text).strip()) >= 40
    if (
        has_problem_signal
        and stakeholders
        and has_evidence_substance
        and rel.theme_relevance_score >= OPPORTUNITY_RELEVANCE_THRESHOLD
    ):
        opp = RealWorldProblemOpportunity(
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
            source_authenticity=auth,
            theme_relevance_score=rel.theme_relevance_score,
            confidence=rel.confidence,
            matched_domains=rel.matched_domains,
            direct_domain=rel.direct_domain,
            cross_domains=rel.cross_domains,
            relevance_explanation=f"Accepted as real-world problem opportunity (stakeholders={stakeholders}): {rel.explanation}",
            deduplication_key=deduplication_key,
        )
        return opp, rel, auth, opp.relevance_explanation

    if rel.theme_relevance_score >= RESEARCH_RELEVANCE_THRESHOLD:
        src_type = _infer_supporting_source_type(source_url, title, combined_low)
        ev = SupportingResearchEvidence(
            run_id=run_id,
            title=title,
            source_url=source_url,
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
            relevance_explanation=f"Accepted as supporting research ({src_type.value}): {rel.explanation}",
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
        key = str(item.get("deduplication_key", "")).strip()
        if url and url in seen_urls:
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

        if url:
            seen_urls.add(url)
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
) -> dict[str, Any]:
    """Compute V3 discovery quality, diversity, confidence, and relevance metrics."""
    records_per_source: dict[str, int] = {}
    records_per_strategy: dict[str, int] = {}
    searched_domains: set[str] = set()
    used_sources: set[str] = set()
    used_strategies: set[str] = set()

    for q in executed_query_specs:
        d = q.get("domain_name", "")
        s = q.get("source_id", "")
        st = q.get("search_strategy", "")
        cnt = int(q.get("result_count", 0))
        if d:
            searched_domains.add(d)
        if s:
            used_sources.add(s)
            records_per_source[s] = records_per_source.get(s, 0) + cnt
        if st:
            used_strategies.add(st)
            records_per_strategy[st] = records_per_strategy.get(st, 0) + cnt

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
        "unique_competition_problem_statements": len(cps_list),
        "unique_real_world_opportunities": len(opp_list),
        "supporting_research_evidence": len(ev_list),
        "duplicate_rate": round(duplicates_removed / max(1, raw_count), 3),
        "source_diversity": len(used_sources),
        "search_strategy_diversity": len(used_strategies),
        "domain_diversity": len(searched_domains),
        "records_per_source": records_per_source,
        "records_per_strategy": records_per_strategy,
        "classification_confidence_distribution": _dist(confidences),
        "relevance_distribution": _dist(relevances),
        "unsearched_domains": [d for d in all_domains if d not in searched_domains],
        "unsearched_strategies": [s for s in all_strategies if s not in used_strategies],
    }

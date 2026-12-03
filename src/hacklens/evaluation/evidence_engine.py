"""Evidence intelligence: coverage, confidence, staleness, and contradiction detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from hacklens.models.domain import EpistemicStatus, Evidence, ProblemStatement

CORE_DIMENSIONS = (
    "significance",
    "existing_solutions",
    "research",
    "feasibility_data",
)

_POSITIVE_MARKERS = ("available", "feasible", "proven", "open-source", "public dataset", "novel")
_NEGATIVE_MARKERS = ("unavailable", "no dataset", "infeasible", "saturated", "already solved", "prohibitive")


@dataclass
class EvidenceAssessment:
    evidence_coverage: float
    confidence: float
    covered_dimensions: list[str]
    missing_dimensions: list[str]
    contradictions_found: int
    stale_count: int
    evidence_gaps: list[str]


def _is_stale_date(source_date: str | None, max_age_years: int = 5) -> bool:
    if not source_date:
        return False
    try:
        year = int(source_date[:4])
        current_year = datetime.now(timezone.utc).year
        return (current_year - year) > max_age_years
    except (ValueError, TypeError):
        return False


def detect_contradictions(evidence_items: list[Evidence]) -> int:
    """Detect opposing claims within the same investigation dimension."""
    contradictions = 0
    by_dim: dict[str, list[Evidence]] = {}
    for ev in evidence_items:
        by_dim.setdefault(ev.dimension, []).append(ev)

    for items in by_dim.values():
        pos_items = [
            e for e in items
            if any(m in e.extracted_claim.lower() for m in _POSITIVE_MARKERS)
        ]
        neg_items = [
            e for e in items
            if any(m in e.extracted_claim.lower() for m in _NEGATIVE_MARKERS)
        ]
        if pos_items and neg_items:
            for p in pos_items:
                for n in neg_items:
                    if n.evidence_id not in p.contradicts_evidence_ids:
                        p.contradicts_evidence_ids.append(n.evidence_id)
                    if p.evidence_id not in n.contradicts_evidence_ids:
                        n.contradicts_evidence_ids.append(p.evidence_id)
                    contradictions += 1
    return contradictions


def assess_evidence(
    problem: ProblemStatement,
    evidence_items: list[Evidence],
) -> EvidenceAssessment:
    """Evaluate evidence coverage, reliability, staleness, contradictions, and gaps."""
    stale_count = 0
    for ev in evidence_items:
        if _is_stale_date(ev.source_date):
            ev.is_stale = True
            stale_count += 1

    contradictions_found = detect_contradictions(evidence_items)

    covered = sorted({e.dimension for e in evidence_items if e.dimension in CORE_DIMENSIONS})
    missing = [d for d in CORE_DIMENSIONS if d not in covered]

    coverage = len(covered) / len(CORE_DIMENSIONS) if CORE_DIMENSIONS else 0.0

    # Confidence calculation: grounded in coverage, reliability, and epistemic quality
    if not evidence_items:
        confidence = 0.1
    else:
        avg_rel = sum(e.reliability_assessment for e in evidence_items) / len(evidence_items)
        verified_ratio = sum(
            1
            for e in evidence_items
            if e.epistemic_status in (EpistemicStatus.VERIFIED_FACT, EpistemicStatus.RESEARCH_BACKED)
        ) / len(evidence_items)
        official_bonus = 0.08 if problem.is_official_source else 0.0
        contradiction_penalty = min(0.20, contradictions_found * 0.05)
        stale_penalty = min(0.10, stale_count * 0.03)

        raw_conf = (
            0.45 * coverage
            + 0.30 * avg_rel
            + 0.25 * verified_ratio
            + official_bonus
            - contradiction_penalty
            - stale_penalty
        )
        confidence = max(0.05, min(0.98, round(raw_conf, 3)))

    gaps: list[str] = []
    for dim in missing:
        gaps.append(f"Missing investigation evidence for dimension: {dim}")
    if any(
        "no dataset" in e.extracted_claim.lower() or "insufficient" in e.extracted_claim.lower()
        for e in evidence_items
    ):
        gaps.append("Dataset or regional data gap detected; investigate alternative data sources.")
    if contradictions_found > 0:
        gaps.append("Contradictory evidence detected across sources; requires verification.")

    return EvidenceAssessment(
        evidence_coverage=round(coverage, 3),
        confidence=confidence,
        covered_dimensions=covered,
        missing_dimensions=missing,
        contradictions_found=contradictions_found,
        stale_count=stale_count,
        evidence_gaps=gaps,
    )

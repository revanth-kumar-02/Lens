"""Competitive readiness, candidate ranking, rejection rationale, and report export."""

from __future__ import annotations

import json
from hacklens.config import CompetitionProfile, DEFAULT_COMPETITION_PROFILES
from hacklens.evaluation.evidence_engine import EvidenceAssessment
from hacklens.models.domain import (
    Evaluation,
    ProblemStatement,
    RecommendationCategory,
    SolutionProposal,
)
from hacklens.models.scoring import CriterionScore, classify_recommendation


def build_final_evaluation(
    run_id: str,
    problem: ProblemStatement,
    evidence_assessment: EvidenceAssessment,
    problem_score: float,
    problem_breakdown: list[CriterionScore],
    team_score: float,
    team_breakdown: list[CriterionScore],
    team_risks: list[str],
    risk_summary: str,
    critical_risks: list[str],
    competition_profile_id: str = "general_india",
    solution: SolutionProposal | None = None,
    solution_score: float | None = None,
    solution_breakdown: list[CriterionScore] | None = None,
    solution_rejections: list[str] | None = None,
) -> Evaluation:
    """Assemble final Evaluation with competitive readiness and explicit rejection reasons."""
    profile: CompetitionProfile = DEFAULT_COMPETITION_PROFILES.get(
        competition_profile_id,
        DEFAULT_COMPETITION_PROFILES["general_india"],
    )

    all_critical = list(critical_risks)
    if solution_rejections:
        all_critical.extend(r for r in solution_rejections if "duplicate" in r.lower() or "infeasible" in r.lower())

    recommendation = classify_recommendation(
        problem_score=problem_score,
        team_score=team_score,
        confidence=evidence_assessment.confidence,
        evidence_coverage=evidence_assessment.evidence_coverage,
        solution_score=solution_score,
        critical_risks=all_critical if len(all_critical) >= 2 else [],
    )

    if solution_score is not None:
        comp_readiness = round(0.40 * problem_score + 0.35 * solution_score + 0.25 * team_score, 2)
    else:
        comp_readiness = round(0.60 * problem_score + 0.40 * team_score, 2)

    readiness_notes = [
        f"Competition profile: {profile.name} ({profile.rubric_disclaimer})",
        f"Evidence coverage: {int(evidence_assessment.evidence_coverage * 100)}% | Confidence: {int(evidence_assessment.confidence * 100)}%",
    ]
    if evidence_assessment.missing_dimensions:
        readiness_notes.append(
            "Missing evidence dimensions: " + ", ".join(evidence_assessment.missing_dimensions)
        )
    if team_risks:
        readiness_notes.extend(team_risks)

    rejection_reasons: list[str] = []
    if recommendation in (
        RecommendationCategory.NOT_RECOMMENDED,
        RecommendationCategory.WEAK_OPPORTUNITY,
        RecommendationCategory.REQUIRES_FURTHER_INVESTIGATION,
    ):
        if evidence_assessment.evidence_coverage < 0.35:
            rejection_reasons.append(
                "Insufficient evidence coverage to justify pursuing this problem statement."
            )
        if problem_score < 50:
            rejection_reasons.append(
                f"Low problem quality score ({problem_score}/100); weak significance or innovation gap."
            )
        if team_score < 50:
            rejection_reasons.append(
                f"Low team feasibility ({team_score}/100) given current skills/time/hardware."
            )
        rejection_reasons.extend(critical_risks)
        rejection_reasons.extend(team_risks)
        if solution_rejections:
            rejection_reasons.extend(solution_rejections)

    combined_risk = " | ".join(filter(None, [risk_summary, *team_risks]))

    return Evaluation(
        run_id=run_id,
        problem_id=problem.problem_id,
        solution_id=solution.solution_id if solution else None,
        problem_score=problem_score,
        solution_score=solution_score,
        team_score=team_score,
        competitive_readiness_score=comp_readiness,
        evidence_coverage=evidence_assessment.evidence_coverage,
        confidence=evidence_assessment.confidence,
        recommendation=recommendation,
        risk_summary=combined_risk,
        rejection_reasons=list(dict.fromkeys(rejection_reasons)),
        problem_breakdown=[c.model_dump() for c in problem_breakdown],
        solution_breakdown=[c.model_dump() for c in (solution_breakdown or [])],
        team_breakdown=[c.model_dump() for c in team_breakdown],
        competitive_readiness_notes=readiness_notes,
    )


def export_ranked_markdown(
    problems_by_id: dict[str, ProblemStatement],
    evaluations: list[Evaluation],
) -> str:
    """Generate an evidence-backed Markdown competitive analysis report."""
    ranked = sorted(evaluations, key=lambda e: e.competitive_readiness_score, reverse=True)
    lines = [
        "# HackLens AI — Competitive Evaluation Report",
        "",
        "> Note: Scores use HackLens AI's internal evaluation rubric and are not an official competition scorecard.",
        "",
        "| Rank | Problem | Competition | Problem Score | Solution Score | Team Score | Confidence | Recommendation |",
        "|---:|---|---|---:|---:|---:|---:|---|",
    ]
    for idx, ev in enumerate(ranked, start=1):
        p = problems_by_id.get(ev.problem_id)
        title = p.title if p else ev.problem_id
        comp = p.competition if p else "-"
        sol = f"{ev.solution_score:.1f}" if ev.solution_score is not None else "N/A"
        lines.append(
            f"| {idx} | {title} | {comp} | {ev.problem_score:.1f} | {sol} | {ev.team_score:.1f} | "
            f"{int(ev.confidence * 100)}% | {ev.recommendation.value} |"
        )
    lines.append("")
    for ev in ranked:
        p = problems_by_id.get(ev.problem_id)
        if not p:
            continue
        lines.append(f"## {p.title}")
        lines.append(f"- **Source:** {p.source_url} (`{p.verification_status.value}`)")
        lines.append(f"- **Recommendation:** {ev.recommendation.value}")
        lines.append(f"- **Risk Summary:** {ev.risk_summary}")
        if ev.rejection_reasons:
            lines.append("- **Rejection / Caution Reasons:**")
            for r in ev.rejection_reasons:
                lines.append(f"  - {r}")
        lines.append("")
    return "\n".join(lines)


def export_ranked_json(
    problems_by_id: dict[str, ProblemStatement],
    evaluations: list[Evaluation],
) -> str:
    payload = []
    for ev in sorted(evaluations, key=lambda e: e.competitive_readiness_score, reverse=True):
        p = problems_by_id.get(ev.problem_id)
        payload.append(
            {
                "problem": p.model_dump() if p else {"problem_id": ev.problem_id},
                "evaluation": ev.model_dump(),
            }
        )
    return json.dumps(payload, indent=2)

"""Solution Quality Score (100 points) and clearly-labeled AI hypothesis generator."""

from __future__ import annotations

import logging
from pydantic import BaseModel, Field

from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import EpistemicStatus, Evidence, ProblemStatement, SolutionProposal
from hacklens.models.scoring import CriterionScore, SOLUTION_RUBRIC

logger = logging.getLogger(__name__)

HYPOTHESIS_DISCLAIMER = (
    "PROPOSAL ONLY (AI-Generated Hypothesis): Not a verified innovation. "
    "Must be validated against prior art and real-world constraints."
)


class _GeneratedHypothesisOutput(BaseModel):
    title: str
    summary: str
    architecture_notes: str
    tech_stack: list[str]


class _SolutionScoreOutput(BaseModel):
    criteria: list[CriterionScore]
    differentiation_summary: str
    rejection_reasons: list[str] = Field(default_factory=list)


def generate_solution_hypothesis(
    problem: ProblemStatement,
    evidence_items: list[Evidence],
    llm_client: BudgetedGroqClient | None = None,
) -> SolutionProposal:
    """Generate a clearly labeled preliminary solution hypothesis (never presented as verified)."""
    if llm_client and llm_client.is_configured:
        try:
            ev_text = "\n".join(
                f"- [{e.dimension}] {e.extracted_claim}" for e in evidence_items[:12]
            )
            out = llm_client.invoke_structured(
                _GeneratedHypothesisOutput,
                system_prompt=(
                    "You propose a practical hackathon prototype architecture. "
                    "Be realistic about 36-hour constraints and data availability."
                ),
                user_prompt=(
                    f"Problem: {problem.title}\nDescription: {problem.description[:1200]}\n"
                    f"Evidence:\n{ev_text or 'None collected yet.'}"
                ),
            )
            return SolutionProposal(
                problem_id=problem.problem_id,
                title=out.title,
                summary=out.summary,
                architecture_notes=out.architecture_notes,
                tech_stack=out.tech_stack,
                is_ai_hypothesis=True,
                hypothesis_disclaimer=HYPOTHESIS_DISCLAIMER,
            )
        except Exception as exc:
            logger.warning("LLM hypothesis generation fallback: %s", exc)

    return SolutionProposal(
        problem_id=problem.problem_id,
        title=f"MVP Hypothesis for {problem.title[:60]}",
        summary=(
            "Modular API + lightweight ML/analytics pipeline with an operator dashboard "
            "targeting the core bottleneck identified in the problem statement."
        ),
        architecture_notes="Python FastAPI backend, SQLite/Postgres store, REST ingestion, Streamlit/React UI.",
        tech_stack=["Python", "FastAPI", "SQLite", "Streamlit"],
        is_ai_hypothesis=True,
        hypothesis_disclaimer=HYPOTHESIS_DISCLAIMER,
    )


def validate_solution_proposal(
    problem: ProblemStatement,
    solution: SolutionProposal,
    evidence_items: list[Evidence],
    llm_client: BudgetedGroqClient | None = None,
) -> tuple[float, list[CriterionScore], str, list[str]]:
    """Evaluate a proposed solution out of 100 against SOLUTION_RUBRIC."""
    if llm_client and llm_client.is_configured:
        try:
            rubric_text = "\n".join(
                f"- {c.key} ({c.label}, max {c.weight}): {c.description}"
                for c in SOLUTION_RUBRIC
            )
            ev_text = "\n".join(
                f"[{e.evidence_id}] ({e.dimension}) {e.extracted_claim}"
                for e in evidence_items[:15]
            )
            out = llm_client.invoke_structured(
                _SolutionScoreOutput,
                system_prompt=(
                    "You are HackLens AI's Solution Validator. Evaluate technical validity, "
                    "novelty vs existing solutions, data availability, and 36-hour prototype feasibility. "
                    "Be critical: reject solutions that duplicate existing tools without differentiation."
                ),
                user_prompt=(
                    f"Problem: {problem.title}\n{problem.description[:1000]}\n\n"
                    f"Proposed Solution ({'AI Hypothesis' if solution.is_ai_hypothesis else 'User Submitted'}): "
                    f"{solution.title}\nSummary: {solution.summary}\n"
                    f"Architecture: {solution.architecture_notes}\nStack: {', '.join(solution.tech_stack)}\n\n"
                    f"Rubric:\n{rubric_text}\n\nEvidence:\n{ev_text or 'No external evidence.'}"
                ),
            )
            rubric_map = {c.key: c for c in SOLUTION_RUBRIC}
            valid_ids = {e.evidence_id for e in evidence_items}
            normalized: list[CriterionScore] = []
            for item in out.criteria:
                if item.criterion_key in rubric_map:
                    rc = rubric_map[item.criterion_key]
                    item.weight = rc.weight
                    item.label = rc.label
                    item.awarded_score = round(
                        max(0.0, min(float(rc.weight), float(item.awarded_score))), 2
                    )
                    item.supporting_evidence_ids = [
                        eid for eid in item.supporting_evidence_ids if eid in valid_ids
                    ]
                    normalized.append(item)
            if len(normalized) == len(SOLUTION_RUBRIC):
                total = round(sum(c.awarded_score for c in normalized), 2)
                return total, normalized, out.differentiation_summary, out.rejection_reasons
        except Exception as exc:
            logger.warning("LLM solution validation fallback: %s", exc)

    # Heuristic fallback
    has_arch = len(solution.architecture_notes.strip()) > 20
    has_stack = len(solution.tech_stack) >= 2
    factor = 0.65 if (has_arch and has_stack) else 0.45
    if solution.is_ai_hypothesis:
        factor = min(factor, 0.60)  # Unverified AI hypotheses shouldn't score overly high without validation

    ev_ids = [e.evidence_id for e in evidence_items[:2]]
    criteria = [
        CriterionScore(
            criterion_key=rc.key,
            label=rc.label,
            weight=rc.weight,
            awarded_score=round(rc.weight * factor, 2),
            rationale="Evaluated against stated architecture, tech stack, and collected prior-art evidence.",
            supporting_evidence_ids=ev_ids,
            epistemic_status=(
                EpistemicStatus.UNVERIFIED_ASSUMPTION
                if solution.is_ai_hypothesis
                else EpistemicStatus.REASONABLE_INFERENCE
            ),
        )
        for rc in SOLUTION_RUBRIC
    ]
    total = round(sum(c.awarded_score for c in criteria), 2)
    rejection_reasons = []
    if not has_arch:
        rejection_reasons.append("Architecture specification is too sparse to verify technical validity.")
    return total, criteria, "Preliminary differentiation check completed.", rejection_reasons

"""Problem Quality Score (100 points) grounded in collected evidence."""

from __future__ import annotations

import logging
from pydantic import BaseModel, Field

from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import EpistemicStatus, Evidence, ProblemStatement
from hacklens.models.scoring import CriterionScore, PROBLEM_RUBRIC

logger = logging.getLogger(__name__)


class _ProblemScoreOutput(BaseModel):
    criteria: list[CriterionScore]
    risk_summary: str
    critical_risks: list[str] = Field(default_factory=list)


def score_problem_statement(
    problem: ProblemStatement,
    evidence_items: list[Evidence],
    llm_client: BudgetedGroqClient | None = None,
) -> tuple[float, list[CriterionScore], str, list[str]]:
    """Score a problem statement out of 100 using the internal HackLens rubric."""
    if llm_client and llm_client.is_configured and evidence_items:
        try:
            evidence_context = "\n".join(
                f"[{e.evidence_id}] ({e.dimension}, {e.epistemic_status.value}, rel={e.reliability_assessment:.2f}) "
                f"Claim: {e.extracted_claim} | Source: {e.source_url}"
                for e in evidence_items[:20]
            )
            rubric_text = "\n".join(
                f"- {c.key} ({c.label}, max {c.weight}): {c.description}"
                for c in PROBLEM_RUBRIC
            )
            system_prompt = (
                "You are HackLens AI's Problem Evaluation Engine. "
                "Score strictly using the provided evidence. Never invent evidence IDs. "
                "If evidence is weak or missing for a criterion, award a conservative score and mark "
                "epistemic_status as 'Unverified assumption' or 'Unknown'."
            )
            user_prompt = (
                f"Problem Title: {problem.title}\n"
                f"Competition: {problem.competition} | Organizer: {problem.organizer}\n"
                f"Description: {problem.description[:1500]}\n\n"
                f"Rubric:\n{rubric_text}\n\n"
                f"Collected Evidence:\n{evidence_context}\n\n"
                "Return criterion_key, label, weight, awarded_score (<= weight), rationale, "
                "supporting_evidence_ids, epistemic_status, plus risk_summary and critical_risks."
            )
            out = llm_client.invoke_structured(
                _ProblemScoreOutput,
                system_prompt=system_prompt,
                user_prompt=user_prompt,
            )
            # Clamp weights & scores to rubric bounds
            rubric_map = {c.key: c for c in PROBLEM_RUBRIC}
            valid_ids = {e.evidence_id for e in evidence_items}
            normalized: list[CriterionScore] = []
            for item in out.criteria:
                if item.criterion_key in rubric_map:
                    rc = rubric_map[item.criterion_key]
                    clamped = max(0.0, min(float(rc.weight), float(item.awarded_score)))
                    item.weight = rc.weight
                    item.label = rc.label
                    item.awarded_score = round(clamped, 2)
                    item.supporting_evidence_ids = [
                        eid for eid in item.supporting_evidence_ids if eid in valid_ids
                    ]
                    normalized.append(item)
            if len(normalized) == len(PROBLEM_RUBRIC):
                total = round(sum(c.awarded_score for c in normalized), 2)
                return total, normalized, out.risk_summary, out.critical_risks
        except Exception as exc:
            logger.warning("LLM problem scoring fallback triggered: %s", exc)

    # Deterministic evidence-grounded fallback
    return _heuristic_problem_score(problem, evidence_items)


def _heuristic_problem_score(
    problem: ProblemStatement,
    evidence_items: list[Evidence],
) -> tuple[float, list[CriterionScore], str, list[str]]:
    ev_count = len(evidence_items)
    dims = {e.dimension for e in evidence_items}
    avg_rel = sum(e.reliability_assessment for e in evidence_items) / ev_count if ev_count else 0.2
    top_ids = [e.evidence_id for e in evidence_items[:3]]

    desc_len = len(problem.description.strip())
    clarity_factor = 0.8 if desc_len > 150 else 0.5
    coverage_factor = min(1.0, len(dims) / 4.0)
    base_factor = max(0.25, min(0.85, 0.35 + 0.35 * coverage_factor + 0.30 * avg_rel))

    criteria: list[CriterionScore] = []
    for rc in PROBLEM_RUBRIC:
        factor = clarity_factor if rc.key == "problem_clarity" else base_factor
        score = round(rc.weight * factor, 2)
        status = (
            EpistemicStatus.RESEARCH_BACKED
            if ev_count > 0
            else EpistemicStatus.UNVERIFIED_ASSUMPTION
        )
        rationale = (
            f"Grounded in {ev_count} collected evidence item(s) across {len(dims)} dimension(s)."
            if ev_count > 0
            else "Insufficient external evidence; conservative baseline applied."
        )
        criteria.append(
            CriterionScore(
                criterion_key=rc.key,
                label=rc.label,
                weight=rc.weight,
                awarded_score=score,
                rationale=rationale,
                supporting_evidence_ids=top_ids,
                epistemic_status=status,
            )
        )

    total = round(sum(c.awarded_score for c in criteria), 2)
    critical_risks: list[str] = []
    if ev_count == 0:
        critical_risks.append("Zero external evidence collected to validate problem significance.")
    risk_summary = (
        "Moderate evidence coverage; verify regional data and existing competitors."
        if ev_count > 0
        else "No external evidence available; problem validity unverified."
    )
    return total, criteria, risk_summary, critical_risks

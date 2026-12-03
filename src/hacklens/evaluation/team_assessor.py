"""Team Feasibility Score (100 points) comparing problem/solution demands against TeamProfile."""

from __future__ import annotations

from hacklens.models.domain import EpistemicStatus, ProblemStatement, SolutionProposal, TeamProfile
from hacklens.models.scoring import CriterionScore, TEAM_RUBRIC

_EXP_LEVEL_SCORE = {
    "none": 0.25,
    "beginner": 0.45,
    "intermediate": 0.72,
    "advanced": 0.92,
    "expert": 0.98,
}


def _exp_factor(level: str) -> float:
    return _EXP_LEVEL_SCORE.get(level.strip().lower(), 0.60)


def assess_team_feasibility(
    problem: ProblemStatement,
    team: TeamProfile,
    solution: SolutionProposal | None = None,
) -> tuple[float, list[CriterionScore], list[str]]:
    """Assess team feasibility out of 100 against TEAM_RUBRIC."""
    text_blob = f"{problem.title} {problem.description} {solution.summary if solution else ''}".lower()

    # 1. Skill coverage (30)
    needs_ai = any(k in text_blob for k in ("ai", "ml", "deep learning", "nlp", "vision", "llm", "predict"))
    needs_mobile = any(k in text_blob for k in ("android", "ios", "mobile app", "flutter", "react native"))
    needs_hardware = any(k in text_blob for k in ("iot", "sensor", "drone", "arduino", "raspberry", "hardware"))

    skill_factors = [_exp_factor(team.backend_experience), _exp_factor(team.frontend_experience)]
    if needs_ai:
        skill_factors.append(_exp_factor(team.ai_ml_experience))
    if needs_mobile:
        skill_factors.append(_exp_factor(team.mobile_experience))
    skill_cov_ratio = sum(skill_factors) / len(skill_factors)

    # Stack overlap bonus if solution specifies tech_stack
    if solution and solution.tech_stack:
        known = {s.lower() for s in team.programming_languages + team.frameworks + team.cloud_infra_skills}
        overlap = sum(1 for t in solution.tech_stack if t.lower() in known)
        stack_ratio = overlap / len(solution.tech_stack)
        skill_cov_ratio = 0.7 * skill_cov_ratio + 0.3 * stack_ratio

    # 2. Dev time and scope (25)
    hours = team.available_dev_time_hours
    if hours >= 48:
        time_ratio = 0.90
    elif hours >= 36:
        time_ratio = 0.75
    elif hours >= 24:
        time_ratio = 0.55
    else:
        time_ratio = 0.35

    # 3. Data and infra availability (15)
    infra_ratio = 0.75 if team.cloud_infra_skills else 0.50
    if needs_hardware and "laptops only" in team.hardware_availability.lower():
        infra_ratio = min(infra_ratio, 0.35)
    if team.budget_inr >= 2000:
        infra_ratio = min(1.0, infra_ratio + 0.10)

    # 4. Integration complexity (15)
    api_count = len(team.external_api_availability)
    integ_ratio = 0.80 if api_count >= 1 else 0.55
    if needs_hardware:
        integ_ratio -= 0.15

    # 5. Demonstration capability (15)
    demo_ratio = 0.82 if team.members >= 3 else 0.65
    if "prototype" in team.previous_project_experience.lower() or team.previous_project_experience.strip():
        demo_ratio = min(0.95, demo_ratio + 0.08)

    ratios = {
        "team_skill_coverage": max(0.1, min(1.0, skill_cov_ratio)),
        "dev_time_scope": max(0.1, min(1.0, time_ratio)),
        "data_infra_availability": max(0.1, min(1.0, infra_ratio)),
        "integration_complexity": max(0.1, min(1.0, integ_ratio)),
        "demonstration_capability": max(0.1, min(1.0, demo_ratio)),
    }

    risks: list[str] = []
    if needs_hardware and "laptops only" in team.hardware_availability.lower():
        risks.append("Problem involves hardware/IoT, but team only has standard laptops available.")
    if needs_ai and _exp_factor(team.ai_ml_experience) < 0.5:
        risks.append("Problem requires AI/ML depth, but team AI/ML experience is beginner/none.")
    if hours < 24:
        risks.append(f"Available time ({hours}h) is tight for a full end-to-end prototype.")

    criteria: list[CriterionScore] = []
    for rc in TEAM_RUBRIC:
        r = ratios[rc.key]
        criteria.append(
            CriterionScore(
                criterion_key=rc.key,
                label=rc.label,
                weight=rc.weight,
                awarded_score=round(rc.weight * r, 2),
                rationale=f"Team '{team.name}' ({team.members} members, {hours}h) scored {int(r * 100)}% fit.",
                epistemic_status=EpistemicStatus.REASONABLE_INFERENCE,
            )
        )

    total = round(sum(c.awarded_score for c in criteria), 2)
    return total, criteria, risks

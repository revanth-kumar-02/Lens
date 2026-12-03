"""Scoring rubrics, weights, and recommendation thresholds."""

from __future__ import annotations

from pydantic import BaseModel, Field

from hacklens.models.domain import EpistemicStatus, RecommendationCategory


class RubricCriterion(BaseModel):
    key: str
    label: str
    weight: int
    description: str


class CriterionScore(BaseModel):
    criterion_key: str
    label: str
    weight: int
    awarded_score: float = Field(ge=0.0)
    rationale: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    epistemic_status: EpistemicStatus = EpistemicStatus.RESEARCH_BACKED


PROBLEM_RUBRIC: list[RubricCriterion] = [
    RubricCriterion(
        key="real_world_significance",
        label="Real-world significance",
        weight=15,
        description="Severity, prevalence, and urgency of the underlying problem.",
    ),
    RubricCriterion(
        key="innovation_opportunity",
        label="Innovation opportunity",
        weight=15,
        description="Gap left by existing commercial, open-source, and research solutions.",
    ),
    RubricCriterion(
        key="technical_depth",
        label="Technical depth",
        weight=15,
        description="Non-trivial engineering, algorithmic, or systems challenge.",
    ),
    RubricCriterion(
        key="feasibility",
        label="Feasibility",
        weight=15,
        description="Realistic solvability within hackathon constraints and available tech.",
    ),
    RubricCriterion(
        key="practical_impact",
        label="Practical impact",
        weight=15,
        description="Tangible benefit to target stakeholders upon adoption.",
    ),
    RubricCriterion(
        key="scalability_sustainability",
        label="Scalability and sustainability",
        weight=10,
        description="Long-term operational viability and ability to scale.",
    ),
    RubricCriterion(
        key="problem_clarity",
        label="Problem clarity",
        weight=10,
        description="Well-defined scope, constraints, and target users.",
    ),
    RubricCriterion(
        key="measurable_outcomes",
        label="Measurable outcomes",
        weight=5,
        description="Clear metrics or KPIs to evaluate success.",
    ),
]

SOLUTION_RUBRIC: list[RubricCriterion] = [
    RubricCriterion(
        key="problem_solution_fit",
        label="Problem-solution fit",
        weight=20,
        description="How directly the proposed solution addresses the core root cause.",
    ),
    RubricCriterion(
        key="technical_validity",
        label="Technical validity",
        weight=15,
        description="Soundness of architecture, algorithms, and system design.",
    ),
    RubricCriterion(
        key="innovation_differentiation",
        label="Innovation and differentiation",
        weight=15,
        description="Clear, defensible advantages over existing solutions.",
    ),
    RubricCriterion(
        key="data_availability",
        label="Data availability",
        weight=10,
        description="Accessible, legal, and sufficient data for training or operation.",
    ),
    RubricCriterion(
        key="prototype_feasibility",
        label="Prototype feasibility",
        weight=15,
        description="Can a working, demonstrable prototype be built in hackathon time.",
    ),
    RubricCriterion(
        key="measurable_validation",
        label="Measurable validation",
        weight=10,
        description="Concrete evaluation plan and verifiable benchmarks.",
    ),
    RubricCriterion(
        key="deployment_sustainability",
        label="Deployment and sustainability",
        weight=10,
        description="Practical deployment path, cost, and maintenance realism.",
    ),
    RubricCriterion(
        key="risk_management",
        label="Risk management",
        weight=5,
        description="Identification and mitigation of key failure modes.",
    ),
]

TEAM_RUBRIC: list[RubricCriterion] = [
    RubricCriterion(
        key="team_skill_coverage",
        label="Team skill coverage",
        weight=30,
        description="Alignment between required technical stack and team skills.",
    ),
    RubricCriterion(
        key="dev_time_scope",
        label="Development time and scope",
        weight=25,
        description="Feasibility of MVP delivery within available team hours.",
    ),
    RubricCriterion(
        key="data_infra_availability",
        label="Data and infrastructure availability",
        weight=15,
        description="Access to required hardware, APIs, cloud budget, and datasets.",
    ),
    RubricCriterion(
        key="integration_complexity",
        label="Integration complexity",
        weight=15,
        description="Manageability of external integrations and dependencies.",
    ),
    RubricCriterion(
        key="demonstration_capability",
        label="Demonstration capability",
        weight=15,
        description="Team's ability to deliver a compelling, reliable live demo.",
    ),
]


RECOMMENDATION_THRESHOLDS: dict[str, float] = {
    "strong_min_composite": 75.0,
    "strong_min_confidence": 0.65,
    "promising_min_composite": 60.0,
    "promising_min_confidence": 0.50,
    "investigate_min_composite": 45.0,
    "weak_min_composite": 30.0,
    "min_evidence_coverage_for_recommend": 0.35,
}


def classify_recommendation(
    problem_score: float,
    team_score: float,
    confidence: float,
    evidence_coverage: float,
    solution_score: float | None = None,
    critical_risks: list[str] | None = None,
    thresholds: dict[str, float] | None = None,
) -> RecommendationCategory:
    """Classify a candidate using configurable thresholds and critical risk gates."""
    t = thresholds or RECOMMENDATION_THRESHOLDS
    critical_risks = critical_risks or []

    if critical_risks:
        return RecommendationCategory.NOT_RECOMMENDED

    if solution_score is not None:
        composite = 0.45 * problem_score + 0.30 * solution_score + 0.25 * team_score
    else:
        composite = 0.65 * problem_score + 0.35 * team_score

    if evidence_coverage < t["min_evidence_coverage_for_recommend"]:
        if composite < t["weak_min_composite"]:
            return RecommendationCategory.NOT_RECOMMENDED
        return RecommendationCategory.REQUIRES_FURTHER_INVESTIGATION

    if composite >= t["strong_min_composite"] and confidence >= t["strong_min_confidence"]:
        return RecommendationCategory.STRONG_CANDIDATE
    if composite >= t["promising_min_composite"] and confidence >= t["promising_min_confidence"]:
        return RecommendationCategory.PROMISING_CANDIDATE
    if composite >= t["investigate_min_composite"]:
        return RecommendationCategory.REQUIRES_FURTHER_INVESTIGATION
    if composite >= t["weak_min_composite"]:
        return RecommendationCategory.WEAK_OPPORTUNITY
    return RecommendationCategory.NOT_RECOMMENDED

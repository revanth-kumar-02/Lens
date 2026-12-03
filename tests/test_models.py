"""Tests for scoring rubrics, recommendation thresholds, and domain models."""

from hacklens.models.domain import RecommendationCategory
from hacklens.models.scoring import (
    PROBLEM_RUBRIC,
    SOLUTION_RUBRIC,
    TEAM_RUBRIC,
    classify_recommendation,
)


def test_rubric_weights_sum_to_100() -> None:
    assert sum(c.weight for c in PROBLEM_RUBRIC) == 100
    assert sum(c.weight for c in SOLUTION_RUBRIC) == 100
    assert sum(c.weight for c in TEAM_RUBRIC) == 100


def test_recommendation_strong_candidate() -> None:
    rec = classify_recommendation(
        problem_score=82.0,
        solution_score=80.0,
        team_score=78.0,
        confidence=0.80,
        evidence_coverage=0.75,
    )
    assert rec == RecommendationCategory.STRONG_CANDIDATE


def test_recommendation_low_coverage_prevents_strong_label() -> None:
    rec = classify_recommendation(
        problem_score=85.0,
        team_score=85.0,
        confidence=0.80,
        evidence_coverage=0.20,
    )
    assert rec == RecommendationCategory.REQUIRES_FURTHER_INVESTIGATION


def test_recommendation_critical_risk_forces_not_recommended() -> None:
    rec = classify_recommendation(
        problem_score=85.0,
        team_score=80.0,
        confidence=0.85,
        evidence_coverage=0.90,
        critical_risks=["Problem is completely solved by existing free official tool."],
    )
    assert rec == RecommendationCategory.NOT_RECOMMENDED

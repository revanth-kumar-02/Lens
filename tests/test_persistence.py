"""Tests for SQLite persistence repository."""

from pathlib import Path

from hacklens.models.domain import (
    Evaluation,
    Evidence,
    ProblemStatement,
    RecommendationCategory,
    ResearchRun,
    TeamProfile,
    VerificationStatus,
)
from hacklens.persistence.database import HackLensRepository


def test_repository_crud_roundtrip(tmp_path: Path) -> None:
    db_file = str(tmp_path / "test_hacklens.db")
    repo = HackLensRepository(db_path=db_file)

    run = ResearchRun(query="AI Agriculture", requested_batch_size=10)
    repo.save_run(run)
    loaded_run = repo.get_run(run.run_id)
    assert loaded_run is not None
    assert loaded_run[0].query == "AI Agriculture"

    prob = ProblemStatement(
        run_id=run.run_id,
        title="Crop Disease Detection in Regional Farms",
        description="Detect leaf blight in regional Indian crops offline.",
        source_url="https://sih.gov.in/problem/101",
        is_official_source=True,
        verification_status=VerificationStatus.OFFICIAL_VERIFIED,
        deduplication_key="abc123",
    )
    repo.save_problems([prob])
    probs = repo.list_problems(run.run_id)
    assert len(probs) == 1
    assert probs[0].is_official_source is True

    ev = Evidence(
        run_id=run.run_id,
        problem_id=prob.problem_id,
        source_url="https://arxiv.org/abs/2301.00001",
        extracted_claim="PlantVillage lacks regional Indian crop varieties.",
        evidence_excerpt="Dataset covers mostly North American cultivars.",
        dimension="feasibility_data",
    )
    repo.save_evidence_batch([ev])
    assert len(repo.list_evidence(run.run_id, prob.problem_id)) == 1

    team = TeamProfile(name="Alpha Builders", members=4)
    repo.save_team_profile(team)
    assert repo.list_team_profiles()[0].name == "Alpha Builders"

    eval_obj = Evaluation(
        run_id=run.run_id,
        problem_id=prob.problem_id,
        problem_score=76.0,
        team_score=72.0,
        competitive_readiness_score=74.4,
        evidence_coverage=0.75,
        confidence=0.70,
        recommendation=RecommendationCategory.PROMISING_CANDIDATE,
    )
    repo.save_evaluation(eval_obj)
    stats = repo.get_dashboard_stats()
    assert stats["total_runs"] == 1
    assert stats["total_problems"] == 1
    assert stats["shortlisted"] == 1

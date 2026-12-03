"""Tests for evidence intelligence, contradiction detection, scoring, and hypothesis labeling."""

from hacklens.evaluation.evidence_engine import assess_evidence
from hacklens.evaluation.problem_scorer import score_problem_statement
from hacklens.evaluation.ranker import build_final_evaluation, export_ranked_markdown
from hacklens.evaluation.solution_validator import generate_solution_hypothesis, validate_solution_proposal
from hacklens.evaluation.team_assessor import assess_team_feasibility
from hacklens.models.domain import EpistemicStatus, Evidence, ProblemStatement, TeamProfile


def test_contradiction_staleness_and_scoring() -> None:
    prob = ProblemStatement(
        run_id="run_1",
        title="Smart Traffic Signal Optimization",
        description="Optimize urban Indian traffic intersections using edge cameras.",
        source_url="https://sih.gov.in/ps/22",
        is_official_source=True,
    )
    ev1 = Evidence(
        problem_id=prob.problem_id,
        source_url="https://arxiv.org/abs/2018.1234",
        source_date="2018-05-01",
        extracted_claim="Public dataset is available for Indian traffic.",
        evidence_excerpt="Dataset released in 2018.",
        dimension="feasibility_data",
        epistemic_status=EpistemicStatus.VERIFIED_FACT,
        reliability_assessment=0.8,
    )
    ev2 = Evidence(
        problem_id=prob.problem_id,
        source_url="https://github.com/example/traffic",
        extracted_claim="No dataset covers tier-2 Indian cities; unavailable.",
        evidence_excerpt="No labeled tier-2 footage exists.",
        dimension="feasibility_data",
        epistemic_status=EpistemicStatus.RESEARCH_BACKED,
        reliability_assessment=0.75,
    )

    assessment = assess_evidence(prob, [ev1, ev2])
    assert assessment.stale_count == 1
    assert assessment.contradictions_found >= 1
    assert len(assessment.missing_dimensions) == 3

    p_score, p_crit, risk_sum, crit_risks = score_problem_statement(prob, [ev1, ev2])
    assert 0.0 <= p_score <= 100.0
    assert len(p_crit) == 8

    hyp = generate_solution_hypothesis(prob, [ev1, ev2])
    assert hyp.is_ai_hypothesis is True
    assert "PROPOSAL ONLY" in hyp.hypothesis_disclaimer

    s_score, s_crit, _, _ = validate_solution_proposal(prob, hyp, [ev1, ev2])
    assert 0.0 <= s_score <= 100.0
    assert len(s_crit) == 8

    team = TeamProfile(members=4, available_dev_time_hours=36)
    t_score, t_crit, _ = assess_team_feasibility(prob, team, solution=hyp)
    assert 0.0 <= t_score <= 100.0
    assert len(t_crit) == 5

    final_ev = build_final_evaluation(
        run_id="run_1",
        problem=prob,
        evidence_assessment=assessment,
        problem_score=p_score,
        problem_breakdown=p_crit,
        team_score=t_score,
        team_breakdown=t_crit,
        team_risks=[],
        risk_summary=risk_sum,
        critical_risks=crit_risks,
        solution=hyp,
        solution_score=s_score,
        solution_breakdown=s_crit,
    )
    md = export_ranked_markdown({prob.problem_id: prob}, [final_ev])
    assert "HackLens AI" in md
    assert prob.title in md

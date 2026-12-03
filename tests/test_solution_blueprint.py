"""Tests for Section 11: Solution Blueprint Generator, Team Adaptation, Persistence, and PDF Export."""

from pathlib import Path

from hacklens.agents.blueprint_generator import BlueprintGenerator
from hacklens.config import Settings
from hacklens.evaluation.blueprint_pdf import export_blueprint_pdf
from hacklens.graph.blueprint_graph import build_blueprint_graph
from hacklens.models.domain import EpistemicStatus, Evidence, ProblemStatement, ResearchRun, TeamProfile
from hacklens.persistence.checkpointer import get_sqlite_checkpointer
from hacklens.persistence.database import HackLensRepository


def test_blueprint_generation_team_adaptation_and_pdf_export(tmp_path: Path) -> None:
    db_path = str(tmp_path / "bp.db")
    repo = HackLensRepository(db_path=db_path)

    run = ResearchRun(query="Rural Water Quality", hackathon_theme="Rural Water Quality")
    repo.save_run(run)

    prob = ProblemStatement(
        run_id=run.run_id,
        title="Automated Rural Water Contamination Alert System",
        description="Detect nitrate and turbidity anomalies in village handpumps and alert local operators.",
        organizer="Ministry of Jal Shakti",
        competition="Smart India Hackathon (SIH)",
        source_url="https://sih.gov.in/ps/water-101",
        is_official_source=True,
    )
    repo.save_problems([prob])

    ev = Evidence(
        run_id=run.run_id,
        problem_id=prob.problem_id,
        source_url="https://arxiv.org/abs/2402.0010",
        extracted_claim="Low-cost turbidity sensors suffer drift without periodic calibration.",
        evidence_excerpt="Field study across 40 rural wells.",
        dimension="feasibility_data",
        epistemic_status=EpistemicStatus.RESEARCH_BACKED,
    )

    team = TeamProfile(
        name="JalRakshak Team",
        members=4,
        programming_languages=["Python", "TypeScript"],
        frameworks=["FastAPI", "React"],
        hardware_availability="Standard laptops only",
        available_dev_time_hours=36,
        budget_inr=1500,
    )
    repo.save_team_profile(team)

    gen = BlueprintGenerator(llm_client=None, search_service=None)
    bp = gen.generate(problem=prob, evidence_items=[ev], team=team, run_research_if_sparse=False)

    assert len(bp.implementation_roadmap) == 8
    assert len(bp.technology_stack) >= 4
    assert all(t.justification and t.responsibility for t in bp.technology_stack)
    assert "JalRakshak Team" in bp.team_adaptation_notes
    assert bp.mvp_strategy.do_not_attempt

    # Save and reload from SQLite
    repo.save_blueprint(bp)
    loaded = repo.get_blueprint_by_problem(prob.problem_id)
    assert loaded is not None
    assert loaded.blueprint_id == bp.blueprint_id

    # Regenerate a single section
    updated = gen.regenerate_section(loaded, "proposed_solution", prob, [ev], team)
    assert updated.proposed_solution.recommended_solution

    # Export 14-section PDF
    pdf_bytes = export_blueprint_pdf(updated, prob, team)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 2500


def test_blueprint_langgraph_subgraph_with_approval_interrupt(tmp_path: Path) -> None:
    db_path = str(tmp_path / "bp_graph.db")
    ckpt_path = str(tmp_path / "bp_ckpt.db")
    repo = HackLensRepository(db_path=db_path)
    settings = Settings(groq_api_key="", tavily_api_key="", hacklens_db_path=db_path)

    prob = ProblemStatement(
        run_id="run_bp",
        title="Smart Grid Fault Localization",
        description="Locate distribution line faults in rural feeders using edge telemetry.",
        source_url="https://sih.gov.in/ps/grid-99",
    )
    team = TeamProfile(name="GridOps", members=3, available_dev_time_hours=36)
    repo.save_team_profile(team)

    checkpointer = get_sqlite_checkpointer(ckpt_path)
    graph = build_blueprint_graph(
        repo=repo,
        settings=settings,
        checkpointer=checkpointer,
        interrupt_for_approval=True,
    )
    cfg = {"configurable": {"thread_id": "bp_thread_1"}}

    # First invoke pauses before approve_blueprint
    paused = graph.invoke(
        {
            "problem_id": prob.problem_id,
            "team_id": team.team_id,
            "problem_dict": prob.model_dump(),
            "team_dict": team.model_dump(),
            "evidence_dicts": [],
        },
        config=cfg,
    )
    assert paused["current_stage"] == "review_feasibility_and_quality"
    assert paused["team_feasibility_score"] > 0

    # Resume after human approval
    resumed = graph.invoke(None, config=cfg)
    assert resumed["current_stage"] == "finalize_blueprint"
    assert resumed["approved"] is True
    assert repo.get_blueprint_by_problem(prob.problem_id) is not None

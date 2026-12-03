"""Acceptance tests for FR-00: Autonomous Hackathon Theme Intelligence."""

from pathlib import Path

from hacklens.agents.theme_intelligence import ThemeIntelligenceEngine
from hacklens.config import ExecutionBudget, Settings
from hacklens.graph.nodes import GraphRuntimeContext
from hacklens.graph.workflow import build_hacklens_graph
from hacklens.models.domain import ProblemStatement, ResearchRun, TechnicalDomain, ThemeDiscoveryPlan, ThemeInterpretation
from hacklens.persistence.checkpointer import get_sqlite_checkpointer
from hacklens.persistence.database import HackLensRepository
from hacklens.tools.search import SearchResult


def test_different_themes_produce_different_domains_and_queries() -> None:
    engine = ThemeIntelligenceEngine(llm_client=None)

    agri_plan = engine.analyze_theme(
        theme="Precision Agriculture & Soil Moisture Telemetry",
        description="Sensor-driven irrigation for smallholder farms.",
        selected_sources=["sih", "unstop"],
        search_budget=24,
    )
    fintech_plan = engine.analyze_theme(
        theme="Decentralized Microfinance & Regulatory Compliance",
        description="Fraud-resistant credit scoring for rural cooperatives.",
        selected_sources=["sih", "devfolio"],
        search_budget=24,
    )

    agri_names = {d.name for d in agri_plan.domains}
    fintech_names = {d.name for d in fintech_plan.domains}
    assert agri_names != fintech_names
    assert all(d.source_queries for d in agri_plan.domains)
    assert all(d.allocated_budget >= 1 for d in agri_plan.domains)


def test_irrelevant_results_rejected_and_hitl_auditability_preserved(tmp_path: Path) -> None:
    db_path = str(tmp_path / "fr00.db")
    repo = HackLensRepository(db_path=db_path)
    engine = ThemeIntelligenceEngine(llm_client=None)

    run = ResearchRun(
        query="Rural Healthcare Diagnostics",
        hackathon_theme="Rural Healthcare Diagnostics",
        requested_batch_size=5,
    )
    repo.save_run(run)

    plan = engine.analyze_theme(
        theme="Rural Healthcare Diagnostics",
        selected_sources=["sih"],
        run_id=run.run_id,
    )
    # Simulate HITL user modification
    original_summary = plan.interpretation.semantic_summary
    plan.interpretation.semantic_summary = "User-edited focus on TB and maternal care."
    plan.is_user_modified = True
    repo.save_theme_plan(plan)

    loaded = repo.get_theme_plan(run.run_id)
    assert loaded is not None
    assert loaded.is_user_modified is True
    assert loaded.interpretation.semantic_summary == "User-edited focus on TB and maternal care."
    assert loaded.original_ai_snapshot["interpretation"]["semantic_summary"] == original_summary

    on_theme = ProblemStatement(
        run_id=run.run_id,
        title="Rural Healthcare Diagnostics for Maternal Anemia",
        description="Point-of-care hemoglobin screening in rural healthcare clinics.",
        source_url="https://sih.gov.in/ps/1",
    )
    off_theme = ProblemStatement(
        run_id=run.run_id,
        title="NFT Gaming Leaderboard",
        description="Blockchain collectibles marketplace for esports tournaments.",
        source_url="https://example.com/nft",
    )

    s_on, m_on = engine.score_theme_relevance(on_theme, plan)
    s_off, _ = engine.score_theme_relevance(off_theme, plan)
    assert s_on > s_off
    assert s_off < 0.12
    assert len(m_on) >= 1


def test_discovery_replanning_and_parallel_execution(tmp_path: Path, monkeypatch) -> None:
    db_path = str(tmp_path / "fr00_graph.db")
    ckpt_path = str(tmp_path / "fr00_ckpt.db")
    settings = Settings(
        groq_api_key="",
        tavily_api_key="",
        hacklens_db_path=db_path,
        hacklens_checkpoint_db_path=ckpt_path,
    )
    repo = HackLensRepository(db_path=db_path)
    budget = ExecutionBudget(
        max_agent_instances=8,
        max_concurrent_tasks=3,
        max_replan_cycles=0,
        search_budget=25,
    )
    run = ResearchRun(
        query="Clean Energy Microgrids",
        hackathon_theme="Clean Energy Microgrids",
        requested_batch_size=8,
        selected_sources=["sih"],
    )
    repo.save_run(run)

    ctx = GraphRuntimeContext(repo=repo, settings=settings, budget=budget)
    call_count = 0

    custom_plan = ThemeDiscoveryPlan(
        run_id=run.run_id,
        interpretation=ThemeInterpretation(
            theme="Clean Energy Microgrids",
            technical_concepts=["solar", "battery", "microgrid"],
        ),
        domains=[
            TechnicalDomain(
                name="Solar Forecasting",
                keywords=["solar", "irradiance"],
                search_priority=1,
                relevance_score=0.9,
            ),
            TechnicalDomain(
                name="Battery Storage",
                keywords=["battery", "lithium"],
                search_priority=2,
                relevance_score=0.85,
            ),
        ],
    )

    def fake_search(query: str, max_results: int = 8, include_domains=None, **kwargs):
        nonlocal call_count
        ctx.search._reserve_search()
        call_count += 1
        # Initial pass for Battery Storage returns empty -> uncovered domain triggers replan_discovery
        if "Battery" in query and call_count <= 2:
            return []
        if "Battery" in query:
            return [
                SearchResult(
                    title=f"Battery Storage Dispatch for Microgrids {call_count}",
                    url=f"https://sih.gov.in/ps/battery-{call_count}",
                    snippet="Lithium battery storage optimization for rural microgrids.",
                    provider="mock",
                )
            ][:max_results]
        return [
            SearchResult(
                title=f"Solar Irradiance Forecasting {call_count}",
                url=f"https://sih.gov.in/ps/solar-{call_count}",
                snippet="Solar irradiance forecasting for rural microgrids.",
                provider="mock",
            ),
            SearchResult(
                title=f"Unrelated Crypto Meme Coin Tracker {call_count}",
                url=f"https://example.com/meme-{call_count}",
                snippet="Track speculative meme tokens on decentralized exchanges.",
                provider="mock",
            ),
        ][:max_results]

    monkeypatch.setattr(ctx.search, "search", fake_search)

    graph = build_hacklens_graph(ctx, checkpointer=get_sqlite_checkpointer(ckpt_path))
    final_state = graph.invoke(
        {
            "run_id": run.run_id,
            "query": run.query,
            "hackathon_theme": run.hackathon_theme,
            "theme_plan_dict": custom_plan.model_dump(),
            "requested_batch_size": 8,
            "competition_profile": "sih",
            "selected_sources": ["sih"],
            "generate_hypotheses": False,
        },
        config={"configurable": {"thread_id": run.run_id}},
    )

    assert final_state["discovery_replan_cycle"] >= 1
    probs = repo.list_problems(run.run_id)
    rejected = [p for p in probs if not p.screening_passed]
    kept = [p for p in probs if p.screening_passed]
    assert len(kept) >= 1
    assert len(rejected) >= 1
    assert all(p.theme_relevance_score >= 0.12 for p in kept)

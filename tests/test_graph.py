"""End-to-end LangGraph workflow test with mocked search results and SQLite checkpointer."""

from pathlib import Path

from hacklens.config import ExecutionBudget, Settings
from hacklens.graph.nodes import GraphRuntimeContext
from hacklens.graph.workflow import build_hacklens_graph
from hacklens.models.domain import ResearchRun, ResearchStatus
from hacklens.persistence.checkpointer import get_sqlite_checkpointer
from hacklens.persistence.database import HackLensRepository
from hacklens.tools.search import SearchResult


def test_full_graph_end_to_end(tmp_path: Path, monkeypatch) -> None:
    db_path = str(tmp_path / "hacklens.db")
    ckpt_path = str(tmp_path / "checkpoints.db")
    settings = Settings(
        groq_api_key="",
        tavily_api_key="",
        hacklens_db_path=db_path,
        hacklens_checkpoint_db_path=ckpt_path,
    )
    repo = HackLensRepository(db_path=db_path)
    budget = ExecutionBudget(max_agent_instances=12, max_replan_cycles=1, search_budget=30)

    run = ResearchRun(
        query="AI healthcare diagnostics",
        requested_batch_size=2,
        selected_sources=["sih"],
    )
    repo.save_run(run)

    ctx = GraphRuntimeContext(repo=repo, settings=settings, budget=budget)

    # Mock search to avoid external network calls in unit tests
    def fake_search(query: str, max_results: int = 8, include_domains=None, **kwargs):
        ctx.search._reserve_search()
        return [
            SearchResult(
                title="AI Rural Tuberculosis Screening Problem Statement",
                url="https://sih.gov.in/ps/tb-screening",
                snippet="Develop an offline-capable chest X-ray triage tool for rural PHCs in India.",
                provider="mock",
            ),
            SearchResult(
                title="AI Rural Tuberculosis Screening Problem Statement",
                url="https://someblog.example.com/tb-screening-copy",
                snippet="Duplicate secondary blog post about TB screening.",
                provider="mock",
            ),
        ][:max_results]

    monkeypatch.setattr(ctx.search, "search", fake_search)

    checkpointer = get_sqlite_checkpointer(ckpt_path)
    graph = build_hacklens_graph(ctx, checkpointer=checkpointer)

    final_state = graph.invoke(
        {
            "run_id": run.run_id,
            "query": run.query,
            "requested_batch_size": 2,
            "competition_profile": "sih",
            "selected_sources": ["sih"],
            "generate_hypotheses": True,
        },
        config={"configurable": {"thread_id": run.run_id}},
    )

    assert final_state["current_stage"] == "generate_final_report"
    assert len(final_state["problems"]) >= 1
    assert len(final_state["evaluations"]) >= 1
    assert "HackLens AI" in final_state["final_report_markdown"]

    loaded = repo.get_run(run.run_id)
    assert loaded is not None
    assert loaded[0].research_status == ResearchStatus.COMPLETED

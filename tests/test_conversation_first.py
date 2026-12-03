"""Tests for Conversation-First session persistence, streaming graph updates, and Q&A."""

from pathlib import Path

from hacklens.config import ExecutionBudget, Settings
from hacklens.models.domain import ConversationMessage, ConversationSession
from hacklens.search.schemas import ProviderName, ProviderStatus, SearchCandidate
from hacklens.services.research_service import ResearchService


def test_conversation_persistence_and_isolation(tmp_path: Path) -> None:
    db_path = str(tmp_path / "conv.db")
    ckpt_path = str(tmp_path / "ckpt.db")
    settings = Settings(
        groq_api_key="",
        tavily_api_key="",
        hacklens_db_path=db_path,
        hacklens_checkpoint_db_path=ckpt_path,
    )
    svc = ResearchService(settings=settings)

    c1 = ConversationSession(
        title="Digital Privacy Hackathon",
        run_id="run_1",
        messages=[ConversationMessage(role="user", content="Digital privacy AI hackathon")],
        extracted_theme="Digital Privacy AI",
        theme_approval_status="approved",
    )
    c2 = ConversationSession(
        title="Sustainable Agriculture",
        messages=[ConversationMessage(role="user", content="Sustainable agriculture")],
    )
    svc.repo.save_conversation(c1)
    svc.repo.save_conversation(c2)

    loaded1 = svc.repo.get_conversation(c1.conversation_id)
    assert loaded1 is not None
    assert loaded1.run_id == "run_1"
    assert len(svc.repo.list_conversations()) == 2


def test_stream_research_run_and_qa(tmp_path: Path, monkeypatch) -> None:
    db_path = str(tmp_path / "stream.db")
    ckpt_path = str(tmp_path / "stream_ckpt.db")
    settings = Settings(
        groq_api_key="",
        tavily_api_key="",
        hacklens_db_path=db_path,
        hacklens_checkpoint_db_path=ckpt_path,
    )
    svc = ResearchService(settings=settings)

    # Mock DuckDuckGoProvider._sync_ddgs_search so no network calls occur
    from hacklens.search.duckduckgo_provider import DuckDuckGoProvider

    monkeypatch.setattr(
        DuckDuckGoProvider,
        "_sync_ddgs_search",
        staticmethod(
            lambda q, max_results, region: [
                {
                    "title": "Digital Privacy Federated Analytics Problem",
                    "href": "https://sih.gov.in/ps/privacy-101",
                    "body": "Privacy-preserving federated analytics for Indian hospitals.",
                }
            ]
        ),
    )

    stages_seen: list[str] = []
    run = svc.stream_research_run(
        query="Digital Privacy AI",
        hackathon_theme="Digital Privacy AI",
        requested_batch_size=2,
        selected_sources=["sih"],
        budget=ExecutionBudget(max_agent_instances=6, max_replan_cycles=0, search_budget=15),
        on_stage_update=lambda node, out: stages_seen.append(node),
    )

    assert "interpret_theme" in stages_seen
    assert "collect_problem_statements" in stages_seen
    assert "generate_final_report" in stages_seen

    ans = svc.answer_research_question(run.run_id, "What are the top opportunities?")
    assert "discovered statements" in ans or "Digital Privacy" in ans

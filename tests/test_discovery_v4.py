"""Regression tests for Discovery Intelligence V4 (Scalable Competition Discovery & Verification)."""

from __future__ import annotations

import pytest

from hacklens.agents.discovery_classifier import (
    classify_discovery_record,
    determine_publication_tier,
    extract_competition_year,
)
from hacklens.agents.discovery_scheduler import build_3d_query_pool, select_next_adaptive_batch
from hacklens.config import ExecutionBudget, Settings
from hacklens.graph.nodes import GraphRuntimeContext, make_nodes
from hacklens.models.domain import (
    CompetitionProblemStatement,
    RealWorldProblemOpportunity,
    ResearchRun,
    SupportingResearchEvidence,
    TechnicalDomain,
    ThemeDiscoveryPlan,
    ThemeInterpretation,
    VerificationStatus,
)
from hacklens.persistence.database import HackLensRepository
from hacklens.search.duckduckgo_provider import DuckDuckGoProvider
from hacklens.search.schemas import SearchRequest
from hacklens.search.search_orchestrator import SearchOrchestrator
from hacklens.search.tavily_provider import TavilyProvider
from hacklens.tools.extract import ContentExtractor, ExtractionOutcome
from hacklens.tools.search import SearchResult


def _v4_plan() -> ThemeDiscoveryPlan:
    return ThemeDiscoveryPlan(
        interpretation=ThemeInterpretation(
            theme="Digital privacy-aware AI solutions.",
            semantic_summary="Privacy-preserving machine learning, federated learning, and confidential inference.",
            technical_concepts=["privacy", "encrypted", "federated", "differential", "confidential"],
        ),
        domains=[
            TechnicalDomain(
                name="Privacy-Preserving Machine Learning",
                description="Encrypted inference and confidential computing.",
                subdomains=["Encrypted Inference"],
                technical_concepts=["privacy", "encrypted", "confidential"],
                keywords=["encrypted inference", "confidential computing", "privacy"],
                relevance_score=0.95,
                search_priority=1,
                allocated_budget=4,
            ),
            TechnicalDomain(
                name="Federated Learning & Edge AI",
                description="On-device training.",
                subdomains=["Federated Learning"],
                technical_concepts=["federated", "edge"],
                keywords=["federated learning", "edge ai"],
                relevance_score=0.88,
                search_priority=2,
                allocated_budget=3,
            ),
        ],
    )


def test_1_and_2_competition_ps_verification_and_organizer_vs_platform_provenance() -> None:
    plan = _v4_plan()
    official_rec, _, _, _ = classify_discovery_record(
        run_id="r1",
        title="SIH 2026 Problem Statement: Encrypted Inference for Healthcare",
        description="Build a confidential computing and encrypted inference solution for hospital diagnostics.",
        source_url="https://www.sih.gov.in/sih2026PS/enc-health",
        organizer="Ministry of Education",
        competition="Smart India Hackathon",
        publication_date="2026-01-15",
        plan=plan,
    )
    assert isinstance(official_rec, CompetitionProblemStatement)
    assert official_rec.publication_tier == "official_organizer"
    assert official_rec.verification_status == VerificationStatus.OFFICIAL_VERIFIED
    assert official_rec.verified_problem_statement is True
    assert len(official_rec.evidence_excerpts) == 1

    platform_rec, _, _, _ = classify_discovery_record(
        run_id="r1",
        title="FutureForge Hackathon 2026 | Devfolio",
        description="Privacy-preserving machine learning track building encrypted inference systems.",
        source_url="https://futureforge-hackathon.devfolio.co/overview",
        organizer="Devfolio",
        competition="FutureForge Hackathon",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(platform_rec, CompetitionProblemStatement)
    assert platform_rec.publication_tier == "recognized_platform"
    assert platform_rec.verification_status == VerificationStatus.SECONDARY_REFERENCE
    assert platform_rec.publication_tier != "official_organizer"


def test_3_and_4_competition_announcement_and_off_theme_rejected() -> None:
    plan = _v4_plan()
    ann, _, _, reason = classify_discovery_record(
        run_id="r3",
        title="Hackathon 2026 Dates Announced | Devfolio",
        description="Register now! Hackathon dates announced for March 2026. Apply now before deadline.",
        source_url="https://demo-fest.devfolio.co/hackathon",
        organizer="Demo",
        competition="Demo Fest",
        publication_date=None,
        plan=plan,
    )
    assert ann is None
    assert "announcement" in reason.lower()

    off_theme, _, _, _ = classify_discovery_record(
        run_id="r4",
        title="SIH 2026 Problem Statement: Drone Crop Spraying",
        description="Build an autonomous agricultural drone for pesticide spraying on farms.",
        source_url="https://www.sih.gov.in/ps/agri-drone",
        organizer="SIH",
        competition="SIH",
        publication_date=None,
        plan=plan,
    )
    assert off_theme is None


def test_5_competition_year_extraction() -> None:
    assert extract_competition_year("https://sih.gov.in/sih2026PS", "SIH", "") == "2026"
    assert extract_competition_year("https://sih.gov.in/Anantha-SiriusSIH25040.pdf", "SIH", "") == "2025"
    assert extract_competition_year("https://nitc.ac.in/rcai", "RCAI 2027 Hackathon", "") == "2027"


def test_6_and_7_two_stage_opportunity_recall_and_snippet_uncertainty(tmp_path, monkeypatch) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "stage_b.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=ExecutionBudget(search_budget=10),
    )
    nodes = make_nodes(ctx)
    plan = _v4_plan()

    # Snippet has unmet need + privacy keywords, but NO stakeholder term yet
    raw = [
        {
            "title": "Healthcare AI's Real Bottleneck Is the Data, Not the Model",
            "description": (
                "AI systems fail to anonymize records and risk exposing sensitive diagnostic data "
                "due to lack of encrypted inference pipelines."
            ),
            "source_url": "https://meddare.example.ai/healthcare-ai-bottleneck",
            "competition": "Web",
            "organizer": "MedDARE",
            "theme": "Privacy-Preserving Machine Learning",
            "discovered_under_domain": "Privacy-Preserving Machine Learning",
        },
        {
            "title": "Clinical AI Privacy Bottleneck",
            "description": (
                "Legacy inference pipelines cannot protect sensitive records and risk leakage "
                "without confidential computing."
            ),
            "source_url": "https://unreachable.example.ai/bottleneck",
            "competition": "Web",
            "organizer": "Unreachable",
            "theme": "Privacy-Preserving Machine Learning",
            "discovered_under_domain": "Privacy-Preserving Machine Learning",
        },
    ]

    def fake_extract(self, url: str, max_chars: int = 2500) -> ExtractionOutcome:
        if "meddare.example.ai" in url:
            return ExtractionOutcome(
                url=url,
                text=(
                    "Full report: Hospitals and patients face severe privacy breach risks when "
                    "diagnostic scans are sent unencrypted to cloud AI APIs without federated learning."
                ),
                method="httpx_bs4",
                success=True,
            )
        return ExtractionOutcome(url=url, success=False, error="Connection timeout")

    monkeypatch.setattr(ContentExtractor, "extract_with_metadata", fake_extract)

    state = {"run_id": run.run_id, "theme_plan_dict": plan.model_dump(), "raw_records": raw, "requested_batch_size": 10}
    state.update(nodes["normalize_records"](state))

    # First URL promoted via Stage B full-content verification!
    assert len(state["real_world_opportunities"]) == 1
    assert state["real_world_opportunities"][0]["full_content_verified"] is True
    # Second URL failed Stage B -> retained as supporting evidence + flagged in review queue!
    assert len(state["supporting_research_evidence"]) == 1
    assert len(state["classification_review_queue"]) == 1
    assert state["classification_review_queue"][0]["status"] == "stage_b_retrieval_failed"


def test_8_and_9_adaptive_budget_per_provider_cap_and_source_diversity() -> None:
    plan = _v4_plan()
    pool = build_3d_query_pool(
        plan,
        selected_sources=["sih", "mygov", "devfolio", "unstop", "academic_research"],
    )
    # Cap each provider at 1 query so budget cannot be spent on a single portal
    batch = select_next_adaptive_batch(
        pool,
        batch_size=5,
        domain_counts={},
        source_counts={},
        strategy_counts={},
        category_counts={},
        per_provider_cap=1,
    )
    assert len(batch) == 5
    assert len({q.source_id for q in batch}) == 5


def test_10_duplicate_persistence_across_runs_same_run_id(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "dup_runs.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    cp = CompetitionProblemStatement(
        title="SIH 2026 Encrypted Inference",
        description="Build confidential computing pipeline for healthcare.",
        original_source_url="https://www.sih.gov.in/ps/enc",
    )
    repo.save_discovery_records(run.run_id, competition_problems=[cp])
    repo.save_discovery_records(run.run_id, competition_problems=[cp])
    assert len(repo.list_competition_problem_statements(run.run_id)) == 1


def test_11_stopping_condition_time_and_budget(tmp_path, monkeypatch) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "stop.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    budget = ExecutionBudget(
        search_budget=30,
        discovery_max_queries=4,
        per_provider_query_cap=2,
    )
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=budget,
    )
    nodes = make_nodes(ctx)
    plan = _v4_plan()

    monkeypatch.setattr(
        ctx.search,
        "search",
        lambda query, max_results=8, **kwargs: [
            SearchResult(
                title="SIH 2026 Privacy Problem Statement",
                url=f"https://www.sih.gov.in/ps/{abs(hash(query)) % 9999}",
                snippet="Build encrypted inference and confidential computing solution.",
                provider="mock",
            )
        ],
    )
    state = {
        "run_id": run.run_id,
        "theme_plan_dict": plan.model_dump(),
        "selected_sources": ["sih", "mygov", "devfolio", "unstop"],
        "requested_batch_size": 50,
        "raw_records": [],
        "executed_queries": [],
        "executed_query_specs": [],
        "queries_by_domain": {},
        "results_by_domain": {},
    }
    state.update(nodes["discover_sources"](state))
    state.update(nodes["collect_problem_statements"](state))
    assert len(state["executed_queries"]) <= 4
    assert "cap reached" in state["discovery_stopping_reason"].lower()


@pytest.mark.asyncio
async def test_12_search_provider_fallback_ddg_to_tavily(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)
    monkeypatch.setattr(ddg, "_sync_ddgs_search", lambda q, m, r: (_ for _ in ()).throw(RuntimeError("202 rate limit")))
    tav = TavilyProvider(api_key="ok", max_retries=0)
    monkeypatch.setattr(
        tav,
        "_sync_tavily_search",
        lambda req: {
            "results": [
                {
                    "title": "SIH 2026 Confidential AI",
                    "url": "https://www.sih.gov.in/ps/101",
                    "content": "Encrypted inference challenge.",
                }
            ]
        },
    )
    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="ok"),
        ddg_provider=ddg,
        tavily_provider=tav,
        prefer_tavily_first=False,
    )
    resp = await orch.search(SearchRequest(query="encrypted inference hackathon"))
    assert resp.tavily_invoked is True
    assert len(resp.candidates) == 1

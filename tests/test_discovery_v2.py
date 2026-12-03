"""Regression tests for Discovery Intelligence V2 (14 required scenarios)."""

from __future__ import annotations

import pytest

from hacklens.agents.discovery_classifier import (
    assess_source_authenticity,
    classify_discovery_record,
    evaluate_theme_relevance,
    link_research_evidence,
)
from hacklens.agents.theme_intelligence import ThemeIntelligenceEngine
from hacklens.config import ExecutionBudget, Settings
from hacklens.graph.nodes import GraphRuntimeContext, make_nodes
from hacklens.models.domain import (
    CompetitionProblemStatement,
    ProblemStatement,
    RealWorldProblemOpportunity,
    ResearchRun,
    SupportingResearchEvidence,
    SupportingSourceType,
    TechnicalDomain,
    ThemeDiscoveryPlan,
    ThemeInterpretation,
)
from hacklens.persistence.database import HackLensRepository
from hacklens.search.circuit_breaker import CircuitState
from hacklens.search.duckduckgo_provider import DuckDuckGoProvider
from hacklens.search.schemas import ProviderName, SearchRequest
from hacklens.search.search_orchestrator import SearchOrchestrator
from hacklens.search.tavily_provider import TavilyProvider


def _sample_plan() -> ThemeDiscoveryPlan:
    domains = [
        TechnicalDomain(
            name="Privacy-Preserving Machine Learning",
            description="Encrypted inference and confidential computing for AI.",
            subdomains=["Confidential AI Inference", "Homomorphic Encryption"],
            technical_concepts=["privacy", "encrypted", "confidential"],
            keywords=["encrypted inference", "confidential computing", "privacy"],
            relevance_score=0.95,
            confidence=0.9,
            search_priority=1,
            allocated_budget=3,
        ),
        TechnicalDomain(
            name="Federated Learning & Edge AI",
            description="On-device training without centralizing raw user data.",
            subdomains=["Federated Learning", "On-Device Training"],
            technical_concepts=["federated", "edge", "on-device"],
            keywords=["federated learning", "edge ai", "on-device"],
            relevance_score=0.88,
            confidence=0.85,
            search_priority=2,
            allocated_budget=2,
        ),
    ]
    return ThemeDiscoveryPlan(
        interpretation=ThemeInterpretation(
            theme="Digital privacy-aware AI solutions.",
            semantic_summary="Privacy-preserving ML, federated learning, and confidential inference.",
            technical_concepts=["privacy", "encrypted", "federated", "confidential", "differential"],
        ),
        domains=domains,
    )


def test_1_official_but_off_theme_problem_statement_rejected() -> None:
    plan = _sample_plan()
    rec, rel, auth, reason = classify_discovery_record(
        run_id="run_1",
        title="Agri India Hackathon — Crop Yield Prediction Challenge",
        description="Official hackathon problem statement for soil moisture sensors and irrigation scheduling.",
        source_url="https://innovateindia.mygov.in/agriindiahackathon",
        organizer="MyGov",
        competition="MyGov Challenge",
        publication_date=None,
        plan=plan,
        discovered_under_domain="Privacy-Preserving Machine Learning",
    )
    assert auth.is_official_source is True
    assert rec is None
    assert rel.theme_relevance_score < 0.18
    assert "off-theme" in reason.lower()


def test_2_unofficial_but_relevant_real_world_opportunity() -> None:
    plan = _sample_plan()
    rec, rel, auth, _ = classify_discovery_record(
        run_id="run_2",
        title="Hospital Patient Data Leakage Risk in Cloud AI Diagnostics",
        description=(
            "Hospitals face severe privacy leakage and compliance gaps when sending patient scans "
            "for cloud AI inference without encrypted inference or confidential computing."
        ),
        source_url="https://healthnews.example.org/hospital-ai-privacy-gap",
        organizer="HealthNews",
        competition="Web Discovery",
        publication_date=None,
        plan=plan,
        discovered_under_domain="Privacy-Preserving Machine Learning",
        discovery_query_strategy="real_world_problem",
    )
    assert auth.is_official_source is False
    assert isinstance(rec, RealWorldProblemOpportunity)
    assert rec.record_kind == "real_world_opportunity"
    assert rel.theme_relevance_score >= 0.16
    assert "hospital" in [s.lower() for s in rec.affected_stakeholders] or len(rec.affected_stakeholders) >= 1


def test_3_academic_article_classified_as_supporting_evidence() -> None:
    plan = _sample_plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="run_3",
        title="Efficient Homomorphic Encryption for Privacy-Preserving Machine Learning",
        description="Academic paper evaluating encrypted inference latency in confidential computing.",
        source_url="https://arxiv.org/abs/2501.01234",
        organizer="arXiv",
        competition="Cross-Source",
        publication_date="2025-01-10",
        plan=plan,
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert rec.source_type == SupportingSourceType.ACADEMIC_PAPER


def test_4_github_project_classified_as_implementation_evidence() -> None:
    plan = _sample_plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="run_4",
        title="open-privacy/confidential-inference-sdk",
        description="GitHub repository implementing federated learning and encrypted inference pipelines.",
        source_url="https://github.com/open-privacy/confidential-inference-sdk",
        organizer="GitHub",
        competition="Open Source",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert rec.source_type == SupportingSourceType.GITHUB_REPOSITORY


def test_5_relevant_competition_problem_statement() -> None:
    plan = _sample_plan()
    rec, rel, auth, _ = classify_discovery_record(
        run_id="run_5",
        title="SIH Problem Statement: Confidential Computing for Privacy-Preserving Healthcare AI",
        description=(
            "Build a privacy-preserving machine learning hackathon solution using encrypted inference "
            "and federated learning so hospitals never expose raw patient records."
        ),
        source_url="https://www.sih.gov.in/sih2025PS/privacy-ai",
        organizer="Ministry of Education",
        competition="Smart India Hackathon",
        publication_date="2025-09-01",
        plan=plan,
        discovered_under_domain="Privacy-Preserving Machine Learning",
    )
    assert auth.is_official_source is True
    assert isinstance(rec, CompetitionProblemStatement)
    assert rec.direct_domain == "Privacy-Preserving Machine Learning"
    assert rel.theme_relevance_score >= 0.18


def test_6_duplicate_statement_across_multiple_sources(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "dup.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=ExecutionBudget(search_budget=10),
    )
    nodes = make_nodes(ctx)
    plan = _sample_plan()
    state = {
        "run_id": run.run_id,
        "theme_plan_dict": plan.model_dump(),
        "requested_batch_size": 20,
        "raw_records": [
            {
                "title": "Privacy-Preserving Healthcare AI Challenge",
                "description": "Hackathon problem statement on encrypted inference and federated learning.",
                "source_url": "https://mirror.example.com/ps/1",
                "competition": "SIH",
                "organizer": "Mirror",
                "theme": "Privacy-Preserving Machine Learning",
                "discovered_under_domain": "Privacy-Preserving Machine Learning",
            },
            {
                "title": "Privacy-Preserving Healthcare AI Challenge",
                "description": "Hackathon problem statement on encrypted inference and federated learning.",
                "source_url": "https://www.sih.gov.in/ps/1",
                "competition": "SIH",
                "organizer": "SIH",
                "theme": "Privacy-Preserving Machine Learning",
                "discovered_under_domain": "Privacy-Preserving Machine Learning",
            },
        ],
    }
    state.update(nodes["normalize_records"](state))
    state.update(nodes["deduplicate_records"](state))
    assert len(state["problems"]) == 1
    assert state["problems"][0]["source_url"] == "https://www.sih.gov.in/ps/1"


def test_7_cross_domain_evidence_association() -> None:
    cps = CompetitionProblemStatement(
        title="Confidential Healthcare AI Inference",
        description="Encrypted inference for patient records.",
        original_source_url="https://www.sih.gov.in/ps/1",
        matched_domains=["Privacy-Preserving Machine Learning"],
    )
    opp = RealWorldProblemOpportunity(
        title="On-Device Edge AI Privacy Gap",
        problem_description="Federated learning needed for mobile edge diagnostics.",
        matched_domains=["Federated Learning & Edge AI"],
    )
    ev = SupportingResearchEvidence(
        title="Confidential Computing & Federated Learning Survey",
        source_url="https://arxiv.org/abs/2502.00001",
        source_type=SupportingSourceType.ACADEMIC_PAPER,
        extracted_findings="Combines encrypted inference with federated learning.",
        related_domains=["Privacy-Preserving Machine Learning", "Federated Learning & Edge AI"],
    )
    link_research_evidence([cps], [opp], [ev])
    assert cps.problem_id in ev.related_problem_ids
    assert opp.opportunity_id in ev.related_problem_ids
    assert ev.evidence_id in cps.supporting_evidence
    assert ev.evidence_id in opp.evidence


def test_8_zero_query_domain_marked_unsearched_not_covered() -> None:
    plan = _sample_plan()
    # Cross-domain match only for Federated Learning (0 direct queries executed)
    prob = ProblemStatement(
        title="Encrypted Federated Inference",
        description="Uses confidential computing and federated learning.",
        source_url="https://www.sih.gov.in/ps/9",
        screening_passed=True,
        matched_domains=["Privacy-Preserving Machine Learning", "Federated Learning & Edge AI"],
        discovered_under_domain="Privacy-Preserving Machine Learning",
    )
    stats, _ = ThemeIntelligenceEngine.compute_coverage_and_replan(
        plan=plan,
        problems=[prob],
        queries_by_domain={"Privacy-Preserving Machine Learning": 2, "Federated Learning & Edge AI": 0},
        results_by_domain={"Privacy-Preserving Machine Learning": 4, "Federated Learning & Edge AI": 0},
        remaining_search_budget=5,
    )
    fed_stat = next(s for s in stats if s.domain_name == "Federated Learning & Edge AI")
    assert fed_stat.status == "unsearched"
    assert fed_stat.direct_queries_executed == 0
    assert fed_stat.direct_coverage_ratio == 0.0
    assert fed_stat.cross_domain_matches == 1


def test_9_uncovered_domain_replanning_generates_alternatives(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "replan.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=ExecutionBudget(search_budget=10),
    )
    nodes = make_nodes(ctx)
    plan = _sample_plan()
    ThemeIntelligenceEngine.compute_coverage_and_replan(
        plan=plan,
        problems=[],
        queries_by_domain={"Privacy-Preserving Machine Learning": 1},
        results_by_domain={"Privacy-Preserving Machine Learning": 0},
        remaining_search_budget=6,
    )
    out = nodes["replan_discovery"](
        {
            "run_id": run.run_id,
            "theme_plan_dict": plan.model_dump(),
            "executed_queries": ["site:sih.gov.in privacy"],
            "discovery_replan_cycle": 0,
        }
    )
    assert out["discovery_replan_cycle"] == 1
    assert len(out["discovered_queries"]) >= 2
    assert all(q["query"] != "site:sih.gov.in privacy" for q in out["discovered_queries"])


def test_10_search_budget_exhaustion_records_stopping_reason(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "budget.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    budget = ExecutionBudget(search_budget=1)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=budget,
    )
    ctx.search.orchestrator.search_calls = 1  # Exhausted
    nodes = make_nodes(ctx)
    out = nodes["collect_problem_statements"](
        {
            "run_id": run.run_id,
            "discovered_queries": [
                {"query": "q1", "competition": "SIH", "category": "D1", "source_name": "SIH", "domain_name": "D1"}
            ],
            "executed_queries": [],
            "raw_records": [],
        }
    )
    assert out["raw_records"] == []
    assert "budget" in out["discovery_stopping_reason"].lower()


@pytest.mark.asyncio
async def test_11_and_12_duckduckgo_circuit_open_triggers_tavily_fallback(monkeypatch) -> None:
    ddg = DuckDuckGoProvider(max_retries=0)
    ddg_calls = 0

    def fail_ddg(q, m, r):
        nonlocal ddg_calls
        ddg_calls += 1
        raise RuntimeError("Should not be called when circuit is OPEN")

    monkeypatch.setattr(ddg, "_sync_ddgs_search", fail_ddg)
    tav = TavilyProvider(api_key="test-key", max_retries=0)
    monkeypatch.setattr(
        tav,
        "_sync_tavily_search",
        lambda req: {
            "results": [
                {
                    "title": "Confidential AI Challenge",
                    "url": "https://www.sih.gov.in/ps/confidential",
                    "content": "Privacy-preserving machine learning problem statement.",
                }
            ]
        },
    )
    orch = SearchOrchestrator(
        settings=Settings(tavily_api_key="test-key"),
        ddg_provider=ddg,
        tavily_provider=tav,
        prefer_tavily_first=False,
        circuit_failure_threshold=1,
    )
    orch.circuit_breakers[ProviderName.DUCKDUCKGO].record_failure()
    assert orch.circuit_breakers[ProviderName.DUCKDUCKGO].state == CircuitState.OPEN

    resp = await orch.search(SearchRequest(query="confidential AI hackathon", min_acceptable_results=1))
    assert ddg_calls == 0  # Did not probe DDG while circuit OPEN
    assert resp.tavily_invoked is True
    assert len(resp.candidates) == 1


def test_13_relevance_score_independent_of_source_authenticity() -> None:
    plan = _sample_plan()
    title = "Smart City Water Supply Metering"
    desc = "IoT flow meters for municipal water billing and leak detection."
    auth_official = assess_source_authenticity("https://www.sih.gov.in/ps/water", "SIH", "SIH")
    auth_unofficial = assess_source_authenticity("https://randomblog.org/water", "Blog", "Blog")
    rel_official = evaluate_theme_relevance(title, desc, plan)
    rel_unofficial = evaluate_theme_relevance(title, desc, plan)

    assert auth_official.authenticity_score > auth_unofficial.authenticity_score
    assert rel_official.theme_relevance_score == rel_unofficial.theme_relevance_score


def test_14_native_persistence_of_all_three_record_types(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "native.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)

    cp = CompetitionProblemStatement(
        title="Encrypted Inference Track",
        description="Official competition track for confidential AI.",
        original_source_url="https://www.sih.gov.in/ps/enc",
    )
    opp = RealWorldProblemOpportunity(
        title="SME Clinic Privacy Gap",
        problem_description="Clinics lack privacy-preserving diagnostic AI.",
        original_source_url="https://health.example.org/gap",
    )
    ev = SupportingResearchEvidence(
        title="Differential Privacy Survey",
        source_url="https://arxiv.org/abs/2501.99999",
        source_type=SupportingSourceType.ACADEMIC_PAPER,
        extracted_findings="Epsilon calibration guidelines.",
    )
    repo.save_discovery_records(run.run_id, [cp], [opp], [ev])

    assert len(repo.list_competition_problem_statements(run.run_id)) == 1
    assert len(repo.list_real_world_opportunities(run.run_id)) == 1
    assert len(repo.list_supporting_research_evidence(run.run_id)) == 1
    assert len(repo.list_discovery_records(run.run_id)) == 3

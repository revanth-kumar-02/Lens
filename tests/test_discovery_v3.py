"""Regression tests for Discovery Intelligence V3 (3D scheduling & classification audit)."""

from __future__ import annotations

import pytest

from hacklens.agents.discovery_classifier import (
    classify_discovery_record,
    deduplicate_semantic_records,
    link_research_evidence,
)
from hacklens.agents.discovery_scheduler import (
    build_3d_query_pool,
    select_next_adaptive_batch,
)
from hacklens.config import ExecutionBudget, Settings
from hacklens.graph.nodes import GraphRuntimeContext, make_nodes
from hacklens.models.domain import (
    CompetitionProblemStatement,
    RealWorldProblemOpportunity,
    ResearchRun,
    SupportingResearchEvidence,
    SupportingSourceType,
    TechnicalDomain,
    ThemeDiscoveryPlan,
    ThemeInterpretation,
)
from hacklens.persistence.database import HackLensRepository
from hacklens.tools.search import SearchResult


def _plan_3d() -> ThemeDiscoveryPlan:
    return ThemeDiscoveryPlan(
        interpretation=ThemeInterpretation(
            theme="Digital privacy-aware AI solutions.",
            semantic_summary="Privacy-preserving ML, federated learning, differential privacy, MPC, XAI compliance.",
            technical_concepts=["privacy", "encrypted", "federated", "differential", "confidential", "audit"],
        ),
        domains=[
            TechnicalDomain(
                name="Privacy-Preserving Machine Learning",
                description="Encrypted inference and confidential computing.",
                subdomains=["Encrypted Inference", "Confidential Computing"],
                technical_concepts=["privacy", "encrypted", "confidential"],
                keywords=["encrypted inference", "confidential computing", "privacy"],
                relevance_score=0.95,
                search_priority=1,
                allocated_budget=3,
            ),
            TechnicalDomain(
                name="Federated Learning & Edge AI",
                description="On-device training.",
                subdomains=["Federated Learning", "On-Device AI"],
                technical_concepts=["federated", "edge"],
                keywords=["federated learning", "edge ai"],
                relevance_score=0.88,
                search_priority=2,
                allocated_budget=2,
            ),
            TechnicalDomain(
                name="Differential Privacy & Data Anonymization",
                description="Privacy budget and anonymization.",
                subdomains=["Differential Privacy"],
                technical_concepts=["differential", "anonymization"],
                keywords=["differential privacy", "anonymization"],
                relevance_score=0.90,
                search_priority=2,
                allocated_budget=2,
            ),
        ],
    )


def test_source_compatibility_and_research_strategy_allocation() -> None:
    plan = _plan_3d()
    pool = build_3d_query_pool(
        plan,
        selected_sources=["sih", "academic_research", "github_oss", "web_research"],
    )
    sih_strats = {q.search_strategy for q in pool if q.source_id == "sih"}
    acad_strats = {q.search_strategy for q in pool if q.source_id == "academic_research"}
    gh_strats = {q.search_strategy for q in pool if q.source_id == "github_oss"}

    assert "academic_research_discovery" not in sih_strats
    assert acad_strats == {"academic_research_discovery"}
    assert gh_strats == {"open_source_implementation_discovery"}


def test_source_strategy_and_domain_interleaving() -> None:
    plan = _plan_3d()
    pool = build_3d_query_pool(
        plan,
        selected_sources=["sih", "academic_research", "github_oss", "web_research"],
    )
    batch = select_next_adaptive_batch(
        pool,
        batch_size=3,
        domain_counts={},
        source_counts={},
        strategy_counts={},
        category_counts={},
    )
    assert len(batch) == 3
    assert len({q.domain_name for q in batch}) == 3
    assert len({q.source_id for q in batch}) == 3
    assert len({q.search_strategy for q in batch}) == 3


def test_adaptive_scheduling_deprioritizes_low_yield_source() -> None:
    plan = _plan_3d()
    pool = build_3d_query_pool(plan, selected_sources=["sih", "web_research", "academic_research"])
    # Suppose sih already ran twice with very low yield (0.15), web_research ran once with high yield (0.85)
    batch = select_next_adaptive_batch(
        pool,
        batch_size=2,
        domain_counts={"Privacy-Preserving Machine Learning": 1},
        source_counts={"sih": 2, "web_research": 1, "academic_research": 0},
        strategy_counts={"competition_problem_statements": 2, "real_world_problem_discovery": 1},
        category_counts={"competition_problem_statement": 2, "real_world_opportunity": 1, "supporting_research_evidence": 0},
        source_yields={"sih": 0.15, "web_research": 0.85},
    )
    assert all(q.source_id != "sih" for q in batch)
    assert "academic_research" in {q.source_id for q in batch}


def test_commentary_pages_never_classified_as_real_world_opportunities() -> None:
    plan = _plan_3d()
    commentary_cases = [
        (
            "15 Top Smart India Hackathon Problem Statements",
            "https://bestprojectideas.com/smart-india-hackathon-problem-statements",
            "List of top SIH problem statements covering encrypted inference and confidential computing.",
        ),
        (
            "Smart India Hackathon 2026 Registration, Dates & Problem Statements at sih.gov.in",
            "https://sarkariyojana.com/sih-gov-smart-india-hackathon-registration",
            "Registration dates and guidelines for Smart India Hackathon students and institutions.",
        ),
        (
            "[Inquiry] Need Guidance on SIH25031 Problem Statement for Smart India Hackathon 2025",
            "https://www.reddit.com/r/flutterhelp/comments/1nmjraf/inquiry_need_guidance",
            "Students asking for guidance on SIH25031 privacy and federated learning.",
        ),
        (
            "Smart India Hackathon 2025 Problem Statements | PDF",
            "https://www.scribd.com/document/911964330/Smart-India-Hackathon-Problem-Statements",
            "Mirror PDF listing encrypted inference and differential privacy challenges.",
        ),
    ]
    for title, url, desc in commentary_cases:
        rec, _, _, _ = classify_discovery_record(
            run_id="r_audit",
            title=title,
            description=desc,
            source_url=url,
            organizer="Web",
            competition="SIH",
            publication_date=None,
            plan=plan,
        )
        assert not isinstance(rec, RealWorldProblemOpportunity)


def test_duplicate_opportunity_semantic_merge_preserves_multi_source_urls() -> None:
    opps = [
        RealWorldProblemOpportunity(
            title="Hospital Patient Scan Privacy Leakage in Cloud AI",
            problem_description=(
                "Hospitals face patient data leakage risks when uploading medical scans to cloud AI inference APIs."
            ),
            original_source_url="https://health-a.example.org/scan-privacy",
            deduplication_key="k1",
        ).model_dump(),
        RealWorldProblemOpportunity(
            title="Cloud AI Medical Scan Privacy Leakage for Hospitals",
            problem_description=(
                "Hospitals face patient data leakage risks when uploading medical scans to cloud AI inference services."
            ),
            original_source_url="https://health-b.example.org/hospital-cloud-risk",
            deduplication_key="k2",
        ).model_dump(),
        RealWorldProblemOpportunity(
            title="Banking Fraud Detection Confidential Computing Gap",
            problem_description=(
                "Financial institutions cannot share cross-bank fraud patterns without violating customer privacy."
            ),
            original_source_url="https://fintech.example.org/cross-bank-fraud",
            deduplication_key="k3",
        ).model_dump(),
    ]
    deduped, removed = deduplicate_semantic_records(
        opps,
        url_field="original_source_url",
        text_fields=("title", "problem_description"),
        similarity_threshold=0.50,
    )
    assert len(deduped) == 2
    assert removed == 1
    assert "https://health-b.example.org/hospital-cloud-risk" in deduped[0]["additional_source_urls"]


def test_multiple_evidence_links_across_problems_and_opportunities() -> None:
    p1 = CompetitionProblemStatement(
        title="Encrypted Inference Healthcare Track",
        description="Confidential computing for patient scans.",
        original_source_url="https://sih.gov.in/ps/1",
        matched_domains=["Privacy-Preserving Machine Learning"],
    )
    p2 = CompetitionProblemStatement(
        title="Federated Edge Diagnostics",
        description="On-device federated learning for clinics.",
        original_source_url="https://sih.gov.in/ps/2",
        matched_domains=["Federated Learning & Edge AI"],
    )
    o1 = RealWorldProblemOpportunity(
        title="Hospital Scan Privacy Risk",
        problem_description="Encrypted inference needed for hospital diagnostics.",
        matched_domains=["Privacy-Preserving Machine Learning", "Federated Learning & Edge AI"],
    )
    ev = SupportingResearchEvidence(
        title="Survey of Confidential & Federated AI",
        source_url="https://arxiv.org/abs/2503.00001",
        source_type=SupportingSourceType.ACADEMIC_PAPER,
        extracted_findings="Covers encrypted inference and federated learning.",
        related_domains=["Privacy-Preserving Machine Learning", "Federated Learning & Edge AI"],
    )
    link_research_evidence([p1, p2], [o1], [ev])
    assert len(ev.related_problem_ids) == 3
    assert ev.evidence_id in p1.supporting_evidence
    assert ev.evidence_id in p2.supporting_evidence
    assert ev.evidence_id in o1.evidence


def test_v3_scheduler_enforces_search_budget_and_records_metrics(tmp_path, monkeypatch) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "v3_budget.db"))
    budget = ExecutionBudget(search_budget=10, max_concurrent_tasks=2)
    run = ResearchRun(query="privacy AI", hackathon_theme="Digital privacy-aware AI solutions.")
    repo.save_run(run)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=budget,
    )
    nodes = make_nodes(ctx)
    plan = _plan_3d()

    def fake_search(query: str, max_results: int = 8, **kwargs):
        ctx.search._reserve_search()
        return [
            SearchResult(
                title="Confidential Healthcare AI Inference Challenge",
                url=f"https://arxiv.org/abs/{abs(hash(query)) % 10000}",
                snippet="Encrypted inference and differential privacy benchmark for hospitals.",
                provider="mock",
            )
        ]

    monkeypatch.setattr(ctx.search, "search", fake_search)

    state = {
        "run_id": run.run_id,
        "theme_plan_dict": plan.model_dump(),
        "selected_sources": ["sih", "academic_research", "github_oss", "web_research"],
        "requested_batch_size": 20,
        "raw_records": [],
        "executed_queries": [],
        "executed_query_specs": [],
        "queries_by_domain": {},
        "results_by_domain": {},
    }
    state.update(nodes["discover_sources"](state))
    state.update(nodes["collect_problem_statements"](state))
    state.update(nodes["normalize_records"](state))
    state.update(nodes["deduplicate_records"](state))
    state.update(nodes["screen_candidates"](state))

    # discovery_cap = max(5, int(10 * 0.45)) = 5 (strictly <= budget)
    assert len(state["executed_queries"]) <= 5
    qm = state["discovery_quality_metrics"]
    assert qm["source_diversity"] >= 2
    assert qm["search_strategy_diversity"] >= 2
    assert qm["domain_diversity"] >= 2

"""Regression tests for Discovery Intelligence V3.1 (Data Integrity & Classification Hardening)."""

from __future__ import annotations

import pytest

from hacklens.agents.discovery_classifier import classify_discovery_record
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
    canonicalize_url,
    stable_record_id,
)
from hacklens.persistence.database import HackLensRepository


def _plan() -> ThemeDiscoveryPlan:
    return ThemeDiscoveryPlan(
        interpretation=ThemeInterpretation(
            theme="Digital privacy-aware AI solutions.",
            semantic_summary="Differential privacy, federated learning, encrypted inference, and anonymization.",
            technical_concepts=["privacy", "encrypted", "federated", "differential", "anonymization", "confidential"],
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
                allocated_budget=3,
            ),
            TechnicalDomain(
                name="Privacy-Preserving Data Anonymization",
                description="k-anonymity, l-diversity, and differential privacy.",
                subdomains=["Data Anonymization"],
                technical_concepts=["anonymization", "differential"],
                keywords=["anonymization", "differential privacy", "l-diversity"],
                relevance_score=0.90,
                search_priority=2,
                allocated_budget=2,
            ),
        ],
    )


def test_1_and_3_reprocessing_identical_batch_preserves_stable_ids(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "idem.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=ExecutionBudget(search_budget=10),
    )
    nodes = make_nodes(ctx)
    plan = _plan()
    raw = [
        {
            "title": "Hospital Patient Scan Privacy Leakage in Cloud AI",
            "description": (
                "Hospitals face patient data leakage risks when cloud AI APIs fail to use encrypted inference, "
                "exposing sensitive medical scans without consent."
            ),
            "source_url": "https://www.health.example.org/scan-leakage/?utm_source=test",
            "competition": "Web",
            "organizer": "HealthOrg",
            "theme": "Privacy-Preserving Machine Learning",
            "discovered_under_domain": "Privacy-Preserving Machine Learning",
        }
    ]
    state1 = {"run_id": run.run_id, "theme_plan_dict": plan.model_dump(), "raw_records": raw, "requested_batch_size": 10}
    state1.update(nodes["normalize_records"](state1))
    state1.update(nodes["deduplicate_records"](state1))
    state1.update(nodes["screen_candidates"](state1))
    id_pass1 = state1["real_world_opportunities"][0]["opportunity_id"]

    # Reprocess identical raw batch
    state2 = {"run_id": run.run_id, "theme_plan_dict": plan.model_dump(), "raw_records": raw, "requested_batch_size": 10}
    state2.update(nodes["normalize_records"](state2))
    state2.update(nodes["deduplicate_records"](state2))
    state2.update(nodes["screen_candidates"](state2))
    id_pass2 = state2["real_world_opportunities"][0]["opportunity_id"]

    assert id_pass1 == id_pass2
    assert len(repo.list_real_world_opportunities(run.run_id)) == 1


def test_2_and_4_replanning_and_sqlite_upsert_no_duplicate_rows(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "upsert.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)

    opp1 = RealWorldProblemOpportunity(
        opportunity_id=stable_record_id("opp", run.run_id, "real_world_opportunity", "https://example.org/gap/"),
        title="Clinic Privacy Gap",
        problem_description="Clinics fail to anonymize records.",
        original_source_url="https://example.org/gap/",
        canonical_url=canonicalize_url("https://example.org/gap/"),
    )
    repo.save_discovery_records(run.run_id, opportunities=[opp1])

    # Simulated replan pass producing same canonical URL (without trailing slash) and a brand-new ID
    opp2 = RealWorldProblemOpportunity(
        opportunity_id="opp_brandnew999",
        title="Clinic Privacy Gap",
        problem_description="Clinics fail to anonymize records.",
        original_source_url="https://www.example.org/gap?utm_medium=replan",
        canonical_url=canonicalize_url("https://www.example.org/gap?utm_medium=replan"),
        additional_source_urls=["https://mirror.example.org/gap"],
    )
    repo.save_discovery_records(run.run_id, opportunities=[opp2])

    rows = repo.list_real_world_opportunities(run.run_id)
    assert len(rows) == 1
    assert rows[0].opportunity_id == opp1.opportunity_id  # Preserved original DB ID!
    assert "https://mirror.example.org/gap" in rows[0].additional_source_urls


def test_5_preservation_of_multiple_source_urls(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "multi_url.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    cp1 = CompetitionProblemStatement(
        title="Confidential Healthcare AI",
        description="Encrypted inference track.",
        original_source_url="https://sih.gov.in/ps/1",
        additional_source_urls=["https://mirror1.example.com/ps/1"],
    )
    repo.save_discovery_records(run.run_id, competition_problems=[cp1])
    cp2 = CompetitionProblemStatement(
        title="Confidential Healthcare AI",
        description="Encrypted inference track.",
        original_source_url="https://www.sih.gov.in/ps/1/",
        additional_source_urls=["https://mirror2.example.com/ps/1"],
    )
    repo.save_discovery_records(run.run_id, competition_problems=[cp2])
    saved = repo.list_competition_problem_statements(run.run_id)
    assert len(saved) == 1
    assert set(saved[0].additional_source_urls) == {
        "https://mirror1.example.com/ps/1",
        "https://mirror2.example.com/ps/1",
    }


def test_6_academic_university_pdf_classified_as_supporting_evidence() -> None:
    plan = _plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="r6",
        title="l-Diversity: Privacy Beyond k-Anonymity",
        description="University research paper analyzing l-diversity anonymization guarantees for patients.",
        source_url="https://www.cs.rochester.edu/u/muthuv/ldiversity.pdf",
        organizer="Web",
        competition="Web",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert rec.source_type == SupportingSourceType.ACADEMIC_PAPER


def test_7_third_party_academic_paper_classified_as_supporting_evidence() -> None:
    plan = _plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="r7",
        title="(PDF) A Study on k-anonymity, l-diversity, and t-closeness Techniques of Privacy Preservation Data Publishing",
        description="Research study on data anonymization techniques protecting patients.",
        source_url="https://www.academia.edu/download/93746067/IJIRSTV6I6015.pdf",
        organizer="Web",
        competition="Web",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert rec.source_type == SupportingSourceType.ACADEMIC_PAPER


def test_8_non_academic_pdf_not_classified_as_academic_paper() -> None:
    plan = _plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="r8",
        title="S.No Year Team Name Type Theme Ministry/Organisation Idea Title",
        description="Smart India Hackathon winners PDF listing encrypted inference and privacy problem statements.",
        source_url="https://sih.gov.in/pdf/sihwinners.pdf",
        organizer="SIH",
        competition="SIH",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(rec, CompetitionProblemStatement)


def test_9_news_explainer_rejected_as_opportunity() -> None:
    plan = _plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="r9",
        title="COTI V2's Secret Weapon: Garbled Circuits Explained for the Web3 Era",
        description="Explainer article for developers about encrypted inference and privacy.",
        source_url="https://www.coti.news/news/coti-v2s-secret-weapon-garbled-circuits-explained-for-the-web3-era",
        organizer="CotiNews",
        competition="Web",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert not isinstance(rec, RealWorldProblemOpportunity)


def test_10_stakeholder_keywords_without_unmet_need_not_opportunity() -> None:
    plan = _plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="r10",
        title="Overview of Differential Privacy Tools for Developers and Patients",
        description="Differential privacy libraries help developers and patients with data anonymization workflows.",
        source_url="https://techsite.example.org/dp-tools-overview",
        organizer="TechSite",
        competition="Web",
        publication_date=None,
        plan=plan,
    )
    assert not isinstance(rec, RealWorldProblemOpportunity)


def test_11_genuine_real_world_opportunity_accepted() -> None:
    plan = _plan()
    rec, _, _, _ = classify_discovery_record(
        run_id="r11",
        title="Rural Clinics Cannot Share Diagnostic Scans Without Exposing Patient Identity",
        description=(
            "Rural hospitals lack encrypted inference pipelines and fail to anonymize DICOM metadata, "
            "exposing patients to privacy breach and regulatory penalty risks."
        ),
        source_url="https://healthpolicy.example.org/clinic-ai-privacy-gap",
        organizer="HealthPolicy",
        competition="Web",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(rec, RealWorldProblemOpportunity)
    assert "patients" in rec.affected_stakeholders


def test_12_metrics_consistency_between_db_and_in_memory_and_provider_separation(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "metrics.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=ExecutionBudget(search_budget=10),
    )
    nodes = make_nodes(ctx)
    plan = _plan()
    state = {
        "run_id": run.run_id,
        "theme_plan_dict": plan.model_dump(),
        "requested_batch_size": 10,
        "executed_query_specs": [
            {"domain_name": "Privacy-Preserving Machine Learning", "source_id": "sih", "search_strategy": "competition_problem_statements", "result_count": 1},
            {"domain_name": "Privacy-Preserving Data Anonymization", "source_id": "semantic_replan", "search_strategy": "application_sector", "result_count": 1},
        ],
        "raw_records": [
            {
                "title": "SIH Encrypted Inference Challenge",
                "description": "Hackathon problem statement on confidential computing and encrypted inference.",
                "source_url": "https://www.sih.gov.in/ps/enc-1",
                "competition": "SIH",
                "organizer": "SIH",
                "theme": "Privacy-Preserving Machine Learning",
                "discovered_under_domain": "Privacy-Preserving Machine Learning",
            },
            {
                "title": "l-Diversity: Privacy Beyond k-Anonymity",
                "description": "University academic paper on data anonymization for patients.",
                "source_url": "https://www.cs.rochester.edu/u/muthuv/ldiversity.pdf",
                "competition": "Academic",
                "organizer": "Rochester",
                "theme": "Privacy-Preserving Data Anonymization",
                "discovered_under_domain": "Privacy-Preserving Data Anonymization",
            },
        ],
    }
    state.update(nodes["normalize_records"](state))
    state.update(nodes["deduplicate_records"](state))
    state.update(nodes["screen_candidates"](state))

    qm = state["discovery_quality_metrics"]
    assert qm["unique_competition_problem_statements"] == len(repo.list_competition_problem_statements(run.run_id))
    assert qm["unique_real_world_opportunities"] == len(repo.list_real_world_opportunities(run.run_id))
    assert qm["supporting_research_evidence"] == len(repo.list_supporting_research_evidence(run.run_id))
    assert "semantic_replan" not in qm["unique_source_providers"]
    assert "semantic_replan" in qm["query_origin_labels"]

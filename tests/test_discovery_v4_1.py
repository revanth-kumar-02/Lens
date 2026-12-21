"""Regression tests for Discovery Intelligence V4.1 (Competition Verification & Record Purity)."""

from __future__ import annotations

from hacklens.agents.discovery_classifier import classify_discovery_record, evaluate_theme_relevance
from hacklens.config import ExecutionBudget, Settings
from hacklens.graph.nodes import GraphRuntimeContext, make_nodes
from hacklens.models.domain import (
    CompetitionProblemStatement,
    CompetitionVerificationStatus,
    ResearchRun,
    SupportingResearchEvidence,
    SupportingSourceType,
    TechnicalDomain,
    ThemeDiscoveryPlan,
    ThemeInterpretation,
)
from hacklens.persistence.database import HackLensRepository


def _v41_plan() -> ThemeDiscoveryPlan:
    return ThemeDiscoveryPlan(
        interpretation=ThemeInterpretation(
            theme="Digital privacy-aware AI solutions.",
            semantic_summary="Privacy-preserving ML, federated learning, differential privacy, and data anonymization.",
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


def test_1_devfolio_profile_rejected() -> None:
    rec, _, _, reason = classify_discovery_record(
        run_id="r1",
        title="ADARSH U | Devfolio",
        description="Builder profile with privacy and federated learning hackathon projects.",
        source_url="https://devfolio.co/@adarsh0506",
        organizer="Devfolio",
        competition="Devfolio",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert rec is None
    assert "profile" in reason.lower()


def test_2_faculty_profile_rejected() -> None:
    rec, _, _, reason = classify_discovery_record(
        run_id="r2",
        title="Yogesh Simmhan - Computational and Data Sciences - IISc",
        description="Faculty profile covering federated learning and edge AI systems.",
        source_url="https://cds.iisc.ac.in/faculty/simmhan",
        organizer="IISc",
        competition="IIT & NIT Hackathons",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert rec is None
    assert "profile" in reason.lower()


def test_3_student_achievements_page_rejected() -> None:
    rec, _, _, reason = classify_discovery_record(
        run_id="r3",
        title="Student Achievements and Honors | Faculty of Technology University of Delhi",
        description="Students won prizes in privacy and federated learning hackathons.",
        source_url="https://tnpfot.du.ac.in/students/achievements",
        organizer="DU",
        competition="IIT & NIT Hackathons",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert rec is None
    assert "profile" in reason.lower() or "achievements" in reason.lower()


def test_4_generic_mygov_event_rejected() -> None:
    rec, _, _, reason = classify_discovery_record(
        run_id="r4",
        title="PPC 2023 – Innovate India",
        description="Pariksha Pe Charcha 2023 event for students and privacy awareness.",
        source_url="https://innovateindia.mygov.in/ppc-2023",
        organizer="MyGov",
        competition="MyGov",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert rec is None
    assert "event" in reason.lower()


def test_5_valid_mygov_challenge_accepted_as_verified_ps() -> None:
    rec, _, _, _ = classify_discovery_record(
        run_id="r5",
        title="National Level ISEA Cyber Awareness Grand Challenge – Innovate India",
        description=(
            "Problem Statement: Build and develop a privacy-preserving AI solution for digital privacy "
            "and encrypted inference with clear evaluation deliverables for citizens."
        ),
        source_url="https://innovateindia.mygov.in/national-level-isea-cyber-awareness-grand-challenge",
        organizer="MyGov",
        competition="MyGov Challenge",
        publication_date="2025-01-01",
        plan=_v41_plan(),
    )
    assert isinstance(rec, CompetitionProblemStatement)
    assert rec.publication_tier == "official_organizer"
    assert rec.competition_verification_status == CompetitionVerificationStatus.VERIFIED_PROBLEM_STATEMENT.value
    assert rec.verified_problem_statement is True


def test_6_valid_devfolio_listing_accepted_as_challenge_or_track() -> None:
    rec, _, _, _ = classify_discovery_record(
        run_id="r6",
        title="FutureForge Hackathon 2026 | Devfolio",
        description="Tracks include encrypted inference and federated learning.",
        source_url="https://futureforge-hackathon.devfolio.co/overview",
        organizer="Devfolio",
        competition="FutureForge Hackathon",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert isinstance(rec, CompetitionProblemStatement)
    assert rec.publication_tier == "recognized_platform"
    assert rec.competition_verification_status == CompetitionVerificationStatus.VERIFIED_CHALLENGE_OR_TRACK.value


def test_7_registration_only_page_rejected() -> None:
    rec, _, _, reason = classify_discovery_record(
        run_id="r7",
        title="AI Hackathon 2026 | Devfolio",
        description="Registrations are open! Apply now before the deadline.",
        source_url="https://reg-only.devfolio.co/hackathon",
        organizer="Devfolio",
        competition="AI Hackathon",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert rec is None
    assert "announcement" in reason.lower() or "registration" in reason.lower()


def test_8_and_13_competition_insufficient_content_marked_human_review(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "hr.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    ctx = GraphRuntimeContext(
        repo=repo,
        settings=Settings(groq_api_key="", tavily_api_key=""),
        budget=ExecutionBudget(search_budget=10),
    )
    nodes = make_nodes(ctx)
    state = {
        "run_id": run.run_id,
        "theme_plan_dict": _v41_plan().model_dump(),
        "requested_batch_size": 10,
        "raw_records": [
            {
                "title": "Privacy AI Hackathon Track",
                "description": "Privacy encrypted federated.",  # < 35 chars -> insufficient evidence
                "source_url": "https://www.sih.gov.in/ps/short-1",
                "competition": "SIH",
                "organizer": "SIH",
                "theme": "Privacy-Preserving Machine Learning",
                "discovered_under_domain": "Privacy-Preserving Machine Learning",
            }
        ],
    }
    state.update(nodes["normalize_records"](state))
    assert len(state["competition_problem_statements"]) == 1
    cp = state["competition_problem_statements"][0]
    assert cp["competition_verification_status"] == CompetitionVerificationStatus.REQUIRES_HUMAN_REVIEW.value
    assert cp["verified_problem_statement"] is False
    assert any(q["status"] == "competition_requires_human_review" for q in state["classification_review_queue"])


def test_9_vendor_product_page_classified_as_existing_product() -> None:
    rec, _, _, _ = classify_discovery_record(
        run_id="r9",
        title="Federated Learning Platform for Privacy-Preserving AI",
        description=(
            "Enterprise solution for hospitals and users: book a demo of our federated learning platform "
            "to prevent privacy leakage."
        ),
        source_url="https://sherpa.ai/federated-learning",
        organizer="Sherpa.ai",
        competition="Web",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert rec.source_type == SupportingSourceType.EXISTING_PRODUCT


def test_10_glossary_page_classified_as_glossary() -> None:
    rec, _, _, _ = classify_discovery_record(
        run_id="r10",
        title="Data Anonymization",
        description=(
            "Glossary entry explaining data anonymization for hospital, banks, and researchers "
            "facing privacy leakage risks."
        ),
        source_url="https://www.iterate.ai/ai-glossary/data-anonymization",
        organizer="Iterate.ai",
        competition="Web",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert rec.source_type == SupportingSourceType.GLOSSARY


def test_11_mdpi_academic_paper_classified_as_academic_paper() -> None:
    rec, _, _, _ = classify_discovery_record(
        run_id="r11",
        title="Personal vs. Non-Personal Data Privacy in 6G Networks: Mechanisms, Compliance, and Architectural Patterns",
        description="Research article evaluating privacy leakage risks for users in 6G federated edge AI.",
        source_url="https://www.mdpi.com/2076-3417/16/10/4604",
        organizer="MDPI",
        competition="Web",
        publication_date=None,
        plan=_v41_plan(),
    )
    assert isinstance(rec, SupportingResearchEvidence)
    assert rec.source_type == SupportingSourceType.ACADEMIC_PAPER


def test_12_authenticity_and_relevance_independence() -> None:
    plan = _v41_plan()
    rel1 = evaluate_theme_relevance("Privacy Track", "Encrypted inference for hospitals.", plan)
    rel2 = evaluate_theme_relevance("Privacy Track", "Encrypted inference for hospitals.", plan)
    assert rel1.theme_relevance_score == rel2.theme_relevance_score


def test_14_db_idempotency_after_reclassification(tmp_path) -> None:
    repo = HackLensRepository(db_path=str(tmp_path / "reclass.db"))
    run = ResearchRun(query="privacy AI")
    repo.save_run(run)
    plan = _v41_plan()
    ev, _, _, _ = classify_discovery_record(
        run_id=run.run_id,
        title="Federated Learning Platform for Privacy-Preserving AI",
        description="Enterprise federated learning platform for hospitals.",
        source_url="https://sherpa.ai/federated-learning",
        organizer="Sherpa.ai",
        competition="Web",
        publication_date=None,
        plan=plan,
    )
    assert isinstance(ev, SupportingResearchEvidence)
    repo.save_discovery_records(run.run_id, supporting_evidence=[ev])
    repo.save_discovery_records(run.run_id, supporting_evidence=[ev])
    assert len(repo.list_supporting_research_evidence(run.run_id)) == 1

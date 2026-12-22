"""Comprehensive unit & regression tests for the HackLens discovery quality pipeline."""

from __future__ import annotations

from hacklens.agents.discovery_quality import (
    _LLMBatchItem,
    _LLMBatchResponse,
    classify_candidate_deterministic,
    clean_content_text,
    clean_title,
    normalize_url,
    run_discovery_quality_pipeline,
    score_query_relevance,
    strict_deduplicate_records,
)


class _MockLLM:
    def __init__(self, response: _LLMBatchResponse | None = None, fail: bool = False) -> None:
        self.is_configured = True
        self._response = response
        self._fail = fail
        self.calls = 0

    def invoke_structured(self, schema, system_prompt, user_prompt, fast=True, temperature=0.0):
        self.calls += 1
        if self._fail:
            raise TimeoutError("Simulated OpenRouter timeout")
        return self._response


def test_url_normalization_strips_tracking_and_preserves_meaningful_params():
    assert (
        normalize_url("HTTPS://WWW.SIH.GOV.IN:443//sih2026PS/?utm_source=x&fbclid=abc&track=agri#top")
        == "https://www.sih.gov.in/sih2026PS?track=agri"
    )
    assert normalize_url("ftp://example.com/file") is None
    assert normalize_url("not-a-url") is None


def test_clean_title_recovers_from_invalid_and_url_titles():
    assert clean_title("451", "Smart Groundwater Management for Rural Water Supply.", "https://example.com/1") == (
        "Smart Groundwater Management for Rural Water Supply"
    )
    assert clean_title("https://unstop.com/api/competition/Hackathon_Problem_Statements_.pdf", "", "https://unstop.com/api/competition/Hackathon_Problem_Statements_.pdf") != "451"
    assert not clean_title("404", "Urban water monitoring challenge for Indian municipalities.", "https://example.com/x").isdigit()


def test_strict_deduplication_rules():
    records = [
        {"source_url": "https://example.com/a?utm_source=1", "description": "Same body text here."},
        {"source_url": "https://example.com/a?utm_source=2", "description": "Same body text here."},
        {"source_url": "https://example.com/a", "description": "Updated different body text."},
        {"source_url": "https://example.org/b", "description": "Same body text here."},
    ]
    unique, dupes = strict_deduplicate_records(records)
    assert dupes == 1
    assert len(unique) == 3  # dropped exact (norm_url, hash) dup; kept changed content & different URL


def test_six_known_noisy_examples_are_rejected():
    cases = [
        (
            "http://papjournals.com/index.php/waterlines/article/download/530/451",
            "451",
            "# Smart Groundwater Management: Affordable IoT Based Solutions for Rural Water Supply",
            "academic_journal_pdf",
        ),
        (
            "https://www.iiit.ac.in/iiit-hyderabad-team-the-third-i-won-a-hackathon-on-iot",
            "IIIT Hyderabad team – The Third I won a hackathon on IoT for Smart City",
            "Skip to content CONTACT",
            "past_winners_news_article",
        ),
        (
            "https://unstop.com/hackathons/404-not-foundhackathon-edition-1828118/amp",
            "404 Not Found:Hackathon edition - 2026",
            "# 404 Not Found:Hackathon edition Stages and Timelines PPT Submission",
            "invalid_error_page_title",
        ),
        (
            "https://sih.gov.in/sih-2022-senior-final-result",
            "Smart India Hackathon 2023",
            "| | | | | | | | | | | |---|---|---|---|---|---|---|---|---|---| | 27743 | 29728 |",
            "winners_or_results_page",
        ),
        (
            "https://www.sih.gov.in/uploads/template/Anantha-SiriusSIH2504020250929191926.pdf",
            "SMART INDIA HACKATHON 2025",
            "# SMART INDIA HACKATHON 2025 ## SiriusTECHNICAL APPROACH - Merge multi-source data",
            "submission_template",
        ),
        (
            "https://example.com/empty",
            "Untitled",
            "Skip to content CONTACT",
            "boilerplate_navigation_only",
        ),
    ]
    for url, title, raw_desc, expected_reason in cases:
        cls, _, _ = classify_candidate_deterministic(url, title, raw_desc)
        assert cls is not None and cls.category == "rejected_noise", f"Failed to reject {url}"
        assert cls.rejection_reason == expected_reason


def test_legit_problem_statements_and_event_pages_pass():
    ps_cls, _, _ = classify_candidate_deterministic(
        "https://cepheus.devfolio.co",
        "Cepheus | Devfolio",
        "# Cepheus 2025 ## Detailed Problem Statements ### Smart Water Management - Problem: Inefficient water distribution across rural India requiring IoT telemetry and anomaly detection.",
    )
    assert ps_cls is not None and ps_cls.category == "official_problem_statement"

    ev_cls, _, _ = classify_candidate_deterministic(
        "https://unstop.com/hackathons/national-hackathon-tech-for-agriculture-1640761",
        "National Hackathon: Tech for Agriculture - 2026",
        "Stages and Timelines. Registration open for college teams. Eligibility and prize pool details.",
    )
    assert ev_cls is not None and ev_cls.category == "hackathon_event_page"


def test_query_relevance_is_independent_of_classification():
    agri_query = "precision agriculture soil health rural water management AI IoT"
    assert score_query_relevance(agri_query, "Smart Water IoT", "AI soil health monitoring") > 0.5
    assert score_query_relevance(agri_query, "Dental Clinic Billing", "Insurance claims workflow") == 0.0


def test_markdown_and_boilerplate_cleaning():
    raw = "![img](https://a.com/x.png) Cover image for Hackverse # Track 1 [Read](https://a.com/p) Skip to content CONTACT"
    cleaned = clean_content_text(raw)
    assert "https://" not in cleaned
    assert "Cover image for" not in cleaned
    assert "Skip to content" not in cleaned
    assert "Track 1" in cleaned


def test_llm_batch_classification_and_timeout_resilience():
    records = [
        {
            "source_url": "https://cni.iisc.ac.in/hackathons/gen-AI-2025",
            "title": "IndiaAI Impact Gen-AI Hackathon",
            "description": "Track 1: Crop identification using satellite data and remote sensing imagery for Indian farms.",
        }
    ]
    mock_ok = _MockLLM(
        response=_LLMBatchResponse(
            items=[
                _LLMBatchItem(
                    index=0,
                    category="official_problem_statement",
                    confidence=0.88,
                    reason="Describes an explicit crop identification challenge.",
                    clean_title="Crop Identification Using Satellite Data",
                    domain="AgriTech",
                    ministry_or_organizer="IISc CNI",
                    evidence_text="Crop identification using satellite data",
                )
            ]
        )
    )
    evaluated, audit = run_discovery_quality_pipeline(records, "precision agriculture AI", llm_client=mock_ok)
    assert audit.llm_processed_count == 1
    assert evaluated[0].classification.category == "official_problem_statement"
    assert evaluated[0].domain == "AgriTech"

    mock_fail = _MockLLM(fail=True)
    eval_fb, audit_fb = run_discovery_quality_pipeline(records, "precision agriculture AI", llm_client=mock_fail)
    assert audit_fb.llm_processed_count == 0
    assert eval_fb[0].classification.category == "hackathon_event_page"

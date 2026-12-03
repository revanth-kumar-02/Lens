"""Regression tests A-G for ThemeResolution, ordinal references, and domain quality."""

from hacklens.agents.theme_intelligence import ThemeIntelligenceEngine
from hacklens.agents.theme_resolver import ThemeResolver, collect_theme_options
from hacklens.models.domain import DocumentExtractionResult, TechnicalDomain


def test_a_explicit_theme() -> None:
    resolver = ThemeResolver(llm_client=None)
    res = resolver.resolve("My theme is Digital Privacy-Aware AI Solutions.")
    assert res.requires_clarification is False
    assert res.selected_theme == "Digital Privacy-Aware AI Solutions"
    assert res.selection_method == "Explicit theme"


def test_b_poster_option_selection() -> None:
    doc = DocumentExtractionResult(
        competition_tracks=[
            "AI-Powered Healthcare",
            "Sustainable Precision Agriculture",
            "Digital Education",
        ],
        extraction_confidence=0.88,
    )
    options = collect_theme_options(doc)
    resolver = ThemeResolver(llm_client=None)
    res = resolver.resolve(
        user_message="I selected 2nd theme and can you find me problem statements?",
        extracted_options=options,
        uploaded_filenames=["poster.png"],
        extraction_confidence=doc.extraction_confidence,
    )
    assert res.requires_clarification is False
    assert res.selected_option_index == 2
    assert res.selected_theme == "Sustainable Precision Agriculture"
    assert res.selection_source == "Uploaded poster"
    assert res.selection_method == "Option 2"


def test_c_followup_instruction_preserves_theme() -> None:
    resolver = ThemeResolver(llm_client=None)
    res = resolver.resolve(
        user_message="Find problem statements for this theme.",
        prior_selected_theme="Sustainable Precision Agriculture",
    )
    assert res.requires_clarification is False
    assert res.selected_theme == "Sustainable Precision Agriculture"
    assert res.detected_intent == "find_problems"


def test_d_theme_correction() -> None:
    options = [
        "AI-Powered Healthcare",
        "Sustainable Precision Agriculture",
        "Digital Education",
    ]
    resolver = ThemeResolver(llm_client=None)
    res = resolver.resolve(
        user_message="Actually, I selected the third theme.",
        extracted_options=options,
        prior_selected_theme="Sustainable Precision Agriculture",
        uploaded_filenames=["poster.png"],
    )
    assert res.requires_clarification is False
    assert res.selected_option_index == 3
    assert res.selected_theme == "Digital Education"
    assert res.selection_method == "User correction"


def test_e_no_poster_or_prior_theme_requests_clarification() -> None:
    resolver = ThemeResolver(llm_client=None)
    res = resolver.resolve(
        user_message="I selected the second theme.",
        extracted_options=[],
    )
    assert res.requires_clarification is True
    assert res.selected_theme is None
    assert "upload" in res.clarification_reason.lower() or "specify" in res.clarification_reason.lower()


def test_f_domain_quality_and_distinctness() -> None:
    engine = ThemeIntelligenceEngine(llm_client=None)
    plan = engine.analyze_theme(
        theme="Sustainable Precision Agriculture",
        selected_sources=["sih"],
        search_budget=20,
    )
    val = engine.validate_domains("Sustainable Precision Agriculture", plan.domains)
    assert val.passed is True
    names = [d.name for d in plan.domains]
    assert len(names) == len(set(names))
    assert not any("can & you" in n.lower() or "selected & theme" in n.lower() for n in names)

    # Verify validator rejects duplicate/filler domains
    bad_domains = [
        TechnicalDomain(name="can & you", subdomains=["sub"], keywords=["can"]),
        TechnicalDomain(name="Precision Soil Telemetry", subdomains=["Sensors"], keywords=["soil"]),
        TechnicalDomain(name="Precision Soil Telemetry", subdomains=["Sensors"], keywords=["soil"]),
    ]
    bad_val = engine.validate_domains("Sustainable Precision Agriculture", bad_domains)
    assert bad_val.passed is False
    assert len(bad_val.rejected_domains) == 2


def test_g_conversation_separation_never_overwrites_selected_theme() -> None:
    resolver = ThemeResolver(llm_client=None)
    res = resolver.resolve(
        user_message="Compare top opportunities?",
        prior_selected_theme="Digital Privacy-Aware AI Solutions",
    )
    assert res.selected_theme == "Digital Privacy-Aware AI Solutions"
    assert res.selected_theme != "Compare top opportunities?"

"""Regression tests for Multimodal Poster Intelligence (OCR + Vision fallback + Theme Selection)."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw

from hacklens.agents.document_intelligence import DocumentIntelligenceEngine, UploadedFilePayload
from hacklens.agents.theme_intelligence import ThemeIntelligenceEngine
from hacklens.agents.theme_resolver import ThemeResolver, collect_theme_options
from hacklens.config import ExecutionBudget, Settings
from hacklens.models.domain import ResearchRun
from hacklens.search.duckduckgo_provider import DuckDuckGoProvider
from hacklens.services.research_service import ResearchService


def _make_rcai_poster_bytes() -> bytes:
    """Render a synthetic 2-column RCAI 2027 poster image for self-contained OCR testing."""
    img = Image.new("RGB", (900, 600), color=(20, 26, 92))
    draw = ImageDraw.Draw(img)
    draw.text((40, 30), "RCAI 2027 - NIT CALICUT PRESENTS", fill=(255, 220, 90))
    draw.text((40, 75), "24-HOUR AI HACKATHON", fill=(255, 255, 255))
    # Left column: Theme 01
    draw.text((50, 170), "THEME 01", fill=(255, 220, 90))
    draw.text((50, 210), "Solving India's", fill=(255, 255, 255))
    draw.text((50, 235), "Energy Challenges", fill=(255, 255, 255))
    draw.text((50, 260), "through AI", fill=(255, 255, 255))
    # Right column: Theme 02
    draw.text((480, 170), "THEME 02", fill=(255, 220, 90))
    draw.text((480, 210), "Digital privacy-", fill=(255, 255, 255))
    draw.text((480, 235), "aware AI solutions", fill=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_rcai_poster_ocr_extracts_both_themes_and_resolves_selections() -> None:
    poster_bytes = _make_rcai_poster_bytes()
    settings = Settings(groq_api_key="", tavily_api_key="", groq_vision_model="")
    engine = DocumentIntelligenceEngine(settings=settings)

    doc = engine.analyze_materials(
        [UploadedFilePayload("rcai_2027.png", "image/png", poster_bytes)]
    )
    assert len(doc.theme_options) == 2
    assert doc.theme_options[0].option_number == 1
    assert "Energy" in doc.theme_options[0].exact_theme_title
    assert doc.theme_options[1].option_number == 2
    assert "privacy-aware" in doc.theme_options[1].exact_theme_title.lower()
    assert doc.needs_clarification is False

    options = collect_theme_options(doc)
    resolver = ThemeResolver(llm_client=None)

    # Select Theme 02
    res2 = resolver.resolve(
        "I selected the second theme and can you find me problem statements?",
        extracted_options=options,
        uploaded_filenames=["rcai_2027.png"],
    )
    assert res2.selected_option_index == 2
    assert "privacy-aware" in (res2.selected_theme or "").lower()

    # Select Theme 01
    res1 = resolver.resolve(
        "Use theme 1",
        extracted_options=options,
        uploaded_filenames=["rcai_2027.png"],
    )
    assert res1.selected_option_index == 1
    assert "Energy" in (res1.selected_theme or "")

    # Select by name
    res_name = resolver.resolve(
        "I want the digital privacy theme",
        extracted_options=options,
        uploaded_filenames=["rcai_2027.png"],
    )
    assert res_name.selected_option_index == 2
    assert "privacy-aware" in (res_name.selected_theme or "").lower()


def test_ocr_fallback_when_vision_fails_invalid_model_or_timeout(monkeypatch) -> None:
    poster_bytes = _make_rcai_poster_bytes()
    # Configure an invalid/inaccessible vision model + active Groq key
    settings = Settings(
        groq_api_key="fake-key",
        tavily_api_key="",
        groq_vision_model="nonexistent-vision-model",
    )
    engine = DocumentIntelligenceEngine(settings=settings, llm_client=None)
    # Force model availability check to return False (invalid/inaccessible)
    monkeypatch.setattr(engine, "_is_vision_model_available", lambda client, mid: False)

    doc = engine.analyze_materials([UploadedFilePayload("unofficial_whatsapp_poster.jpg", "image/jpeg", poster_bytes)])
    assert len(doc.theme_options) == 2
    assert not any("404" in u or "model_not_found" in u for u in doc.uncertainties)

    # Simulate Vision API timeout
    monkeypatch.setattr(engine, "_is_vision_model_available", lambda client, mid: True)
    import hacklens.agents.document_intelligence as di_mod

    class _TimeoutGroq:
        def __init__(self, **kwargs):
            self.chat = self
            self.completions = self

        def create(self, **kwargs):
            raise TimeoutError("Vision API timed out")

    monkeypatch.setattr(di_mod, "Groq", _TimeoutGroq)
    doc_timeout = engine.analyze_materials([UploadedFilePayload("poster.png", "image/png", poster_bytes)])
    assert len(doc_timeout.theme_options) == 2


def test_scanned_pdf_ocr_and_pdf_text_extraction(monkeypatch) -> None:
    settings = Settings(groq_api_key="", tavily_api_key="")
    engine = DocumentIntelligenceEngine(settings=settings)

    # Mock PDF reader with 1 text page and 1 scanned image page
    poster_bytes = _make_rcai_poster_bytes()

    class _FakeImg:
        data = poster_bytes

    class _FakePageText:
        images = []

        def extract_text(self):
            return "1. Rural Telemedicine Access\n2. Smart Irrigation Networks\nDeadline: 20 Jan 2027"

    class _FakePageScanned:
        images = [_FakeImg()]

        def extract_text(self):
            return ""

    class _FakeReader:
        def __init__(self, bio):
            self.pages = [_FakePageText(), _FakePageScanned()]

    import hacklens.agents.document_intelligence as di_mod
    monkeypatch.setattr(di_mod, "PdfReader", _FakeReader)

    doc = engine.analyze_materials([UploadedFilePayload("brochure.pdf", "application/pdf", b"%PDF")])
    assert len(doc.theme_options) >= 2
    assert doc.submission_deadline == "20 Jan 2027"


def test_unofficial_poster_domain_generation_and_discovery(tmp_path: Path, monkeypatch) -> None:
    db_path = str(tmp_path / "unofficial.db")
    ckpt_path = str(tmp_path / "unofficial_ckpt.db")
    settings = Settings(
        groq_api_key="",
        tavily_api_key="",
        hacklens_db_path=db_path,
        hacklens_checkpoint_db_path=ckpt_path,
    )
    svc = ResearchService(settings=settings)

    # Dynamic domain generation from resolved Theme 02
    theme = "Digital privacy-aware AI solutions"
    plan = svc.generate_theme_plan(theme=theme, selected_sources=["sih", "unstop"], search_budget=20)
    assert plan.interpretation.theme == theme
    assert len(plan.domains) >= 3
    val = ThemeIntelligenceEngine.validate_domains(theme, plan.domains)
    assert val.passed is True

    # Discovery proceeds without requiring official organizer verification of poster
    monkeypatch.setattr(
        DuckDuckGoProvider,
        "_sync_ddgs_search",
        staticmethod(
            lambda q, max_results, region: [
                {
                    "title": "Digital Privacy-Aware Federated AI Challenge",
                    "href": "https://unstop.com/hackathons/privacy-ai",
                    "body": "Build digital privacy-aware AI solutions for consumer consent.",
                }
            ]
        ),
    )

    run: ResearchRun = svc.stream_research_run(
        query=theme,
        hackathon_theme=theme,
        requested_batch_size=3,
        selected_sources=["unstop"],
        budget=ExecutionBudget(max_agent_instances=6, max_replan_cycles=0, search_budget=15),
        approved_theme_plan=plan,
    )
    probs = svc.repo.list_problems(run.run_id)
    assert len(probs) >= 1
    assert any(p.screening_passed for p in probs)

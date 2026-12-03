"""Tests for Discovery Studio Document Intelligence (PDF, vision fallback, discrepancy, provenance)."""

from pathlib import Path

from hacklens.agents.document_intelligence import DocumentIntelligenceEngine, UploadedFilePayload
from hacklens.config import Settings
from hacklens.models.domain import ResearchRun
from hacklens.persistence.database import HackLensRepository


def test_pdf_extraction_provenance_and_discrepancy(monkeypatch) -> None:
    settings = Settings(groq_api_key="", tavily_api_key="")
    engine = DocumentIntelligenceEngine(settings=settings)

    # Mock PDF page extraction so we don't need binary PDF generation
    monkeypatch.setattr(
        engine,
        "_extract_pdf_pages",
        lambda data: (
            [
                "Smart India Hackathon 2026\nOrganizer: Ministry of Education\nOfficial Theme: Rural Water Quality Monitoring\nDeadline: 15 October 2026\nhttps://sih.gov.in/2026"
            ],
            1,
        ),
    )

    payload = UploadedFilePayload(
        filename="sih_2026_guidelines.pdf",
        mime_type="application/pdf",
        data=b"%PDF-1.4 mock",
    )
    result = engine.analyze_materials(
        files=[payload],
        manual_name="SIH 2026",
        manual_theme="Quantum Cryptography Hardware",  # Disagrees with PDF theme
    )

    assert result.official_theme == "Rural Water Quality Monitoring"
    assert result.organizer == "Ministry of Education"
    assert result.submission_deadline == "15 October 2026"
    assert "https://sih.gov.in/2026" in result.official_source_links
    assert any(f.source_location == "Page 1" and f.extraction_type == "explicit" for f in result.extracted_fields)
    assert any(d.field == "hackathon_theme" for d in result.discrepancies)
    assert result.needs_clarification is False


def test_unclear_poster_requests_clarification_instead_of_inventing_theme() -> None:
    settings = Settings(groq_api_key="", tavily_api_key="")
    engine = DocumentIntelligenceEngine(settings=settings)

    payload = UploadedFilePayload(
        filename="blurry_poster.png",
        mime_type="image/png",
        data=b"\x89PNG\r\n\x1a\n",
    )
    result = engine.analyze_materials(files=[payload], manual_name="", manual_theme="")

    assert result.official_theme is None
    assert result.needs_clarification is True
    assert "clarify" in result.clarification_prompt.lower() or "clearly state" in result.clarification_prompt.lower()


def test_document_extraction_persistence_roundtrip(tmp_path: Path, monkeypatch) -> None:
    db_path = str(tmp_path / "doc_intel.db")
    repo = HackLensRepository(db_path=db_path)
    run = ResearchRun(query="Rural Water Quality", hackathon_theme="Rural Water Quality")
    repo.save_run(run)

    settings = Settings(groq_api_key="", tavily_api_key="")
    engine = DocumentIntelligenceEngine(settings=settings)
    monkeypatch.setattr(
        engine,
        "_extract_pdf_pages",
        lambda data: (["Official Theme: Rural Water Quality\nhttps://sih.gov.in"], 1),
    )
    doc = engine.analyze_materials(
        files=[UploadedFilePayload("guide.pdf", "application/pdf", b"%PDF")],
        manual_theme="Rural Water Quality",
    )
    doc.run_id = run.run_id
    doc.confirmed_by_user = True
    repo.save_document_extraction(doc)

    loaded = repo.get_document_extraction(run.run_id)
    assert loaded is not None
    assert loaded.confirmed_by_user is True
    assert loaded.official_theme == "Rural Water Quality"
    assert loaded.materials[0].filename == "guide.pdf"

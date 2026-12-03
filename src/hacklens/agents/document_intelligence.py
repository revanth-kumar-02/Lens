"""Document Intelligence Engine: OCR/Vision & PDF extraction with provenance and discrepancy checks."""

from __future__ import annotations

import base64
import io
import json
import logging
import re
from dataclasses import dataclass

from groq import Groq
from pydantic import BaseModel, Field
from pypdf import PdfReader

from hacklens.config import Settings, get_settings
from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import (
    DocumentExtractionResult,
    ExtractedField,
    ThemeDiscrepancy,
    UploadedMaterial,
)
from hacklens.tools.extract import sanitize_untrusted_text

logger = logging.getLogger(__name__)

_URL_RE = re.compile(r"https?://[^\s\)\]>\"']+")
_DEADLINE_RE = re.compile(
    r"(?:deadline|submit by|last date|closing date|due)\s*[:\-]?\s*([A-Za-z0-9, /\-]{4,40})",
    re.IGNORECASE,
)
_NUMBERED_TRACK_RE = re.compile(
    r"^\s*(?:track\s*)?(?:\d+[\.\):]|[-*])\s+([A-Za-z][A-Za-z0-9\s,&/\-]{4,80})$",
    re.IGNORECASE,
)


@dataclass
class UploadedFilePayload:
    filename: str
    mime_type: str
    data: bytes


class _LLMExtractedDatum(BaseModel):
    field_name: str
    value: str
    extraction_type: str = "explicit"  # explicit | inferred
    source_location: str = "Document"
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)


class _LLMDocumentSummary(BaseModel):
    hackathon_name: str | None = None
    organizer: str | None = None
    official_theme: str | None = None
    competition_tracks: list[str] = Field(default_factory=list)
    technical_domains_mentioned: list[str] = Field(default_factory=list)
    problem_descriptions: list[str] = Field(default_factory=list)
    eligibility_requirements: str | None = None
    submission_deadline: str | None = None
    evaluation_criteria: list[str] = Field(default_factory=list)
    important_constraints: list[str] = Field(default_factory=list)
    official_source_links: list[str] = Field(default_factory=list)
    extracted_fields: list[_LLMExtractedDatum] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    extraction_confidence: float = Field(default=0.6, ge=0.0, le=1.0)


class DocumentIntelligenceEngine:
    """Extracts structured hackathon intelligence from PDFs and poster/screenshot images."""

    def __init__(
        self,
        settings: Settings | None = None,
        llm_client: BudgetedGroqClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.llm_client = llm_client or BudgetedGroqClient(settings=self.settings)

    def analyze_materials(
        self,
        files: list[UploadedFilePayload],
        manual_name: str = "",
        manual_theme: str = "",
    ) -> DocumentExtractionResult:
        """Analyze uploaded PDFs and images, preserving source page/region provenance."""
        materials: list[UploadedMaterial] = []
        pdf_chunks: list[tuple[str, int, str]] = []  # (filename, page_num, text)
        image_files: list[UploadedFilePayload] = []

        for f in files:
            is_pdf = f.mime_type == "application/pdf" or f.filename.lower().endswith(".pdf")
            if is_pdf:
                pages, page_count = self._extract_pdf_pages(f.data)
                excerpt = sanitize_untrusted_text(" ".join(pages), max_chars=800)
                materials.append(
                    UploadedMaterial(
                        filename=f.filename,
                        mime_type="application/pdf",
                        size_bytes=len(f.data),
                        page_count=page_count,
                        raw_text_excerpt=excerpt,
                    )
                )
                for idx, txt in enumerate(pages, start=1):
                    if txt.strip():
                        pdf_chunks.append((f.filename, idx, txt))
            else:
                materials.append(
                    UploadedMaterial(
                        filename=f.filename,
                        mime_type=f.mime_type or "image/png",
                        size_bytes=len(f.data),
                        page_count=1,
                        raw_text_excerpt="[Image uploaded for visual/OCR analysis]",
                    )
                )
                image_files.append(f)

        result = DocumentExtractionResult(materials=materials)

        # 1. Analyze images with Groq Vision if configured
        if image_files:
            self._process_images(image_files, result)

        # 2. Analyze PDF text chunks with Groq LLM or deterministic parser
        if pdf_chunks:
            self._process_pdf_chunks(pdf_chunks, result)

        # 3. Evaluate clarity & whether clarification is required
        has_any_theme = bool(result.official_theme or result.competition_tracks)
        if not has_any_theme and not manual_theme.strip():
            result.needs_clarification = True
            result.clarification_prompt = (
                "The uploaded materials did not clearly state an official hackathon theme. "
                "Please enter or clarify the theme below before starting discovery."
            )
            result.uncertainties.append("Official theme could not be confidently identified from uploaded materials.")
        elif result.extraction_confidence < 0.45 and not manual_theme.strip():
            result.needs_clarification = True
            result.clarification_prompt = (
                "Extraction confidence is low (blurry image or sparse text). "
                "Please verify or correct the theme and extracted fields before continuing."
            )

        # 4. Detect discrepancies against manual inputs
        result.discrepancies = self.detect_discrepancies(
            manual_name=manual_name,
            manual_theme=manual_theme,
            extraction=result,
        )
        return result

    @staticmethod
    def _extract_pdf_pages(data: bytes) -> tuple[list[str], int]:
        try:
            reader = PdfReader(io.BytesIO(data))
            pages = [sanitize_untrusted_text(p.extract_text() or "", max_chars=4000) for p in reader.pages]
            return pages, len(reader.pages)
        except Exception as exc:
            logger.warning("PDF extraction failed: %s", exc)
            return [], 0

    def _process_images(
        self,
        image_files: list[UploadedFilePayload],
        result: DocumentExtractionResult,
    ) -> None:
        if not self.settings.has_groq:
            result.uncertainties.append(
                "GROQ_API_KEY not configured; image OCR/vision extraction skipped. Please enter or confirm fields manually."
            )
            result.extraction_confidence = max(result.extraction_confidence, 0.25)
            return

        client = Groq(api_key=self.settings.groq_api_key)
        for img in image_files[:4]:
            b64 = base64.b64encode(img.data).decode("ascii")
            mime = img.mime_type or "image/png"
            prompt = (
                "Extract hackathon details from this image as strict JSON with keys: "
                "hackathon_name, organizer, official_theme, competition_tracks (list), "
                "technical_domains_mentioned (list), problem_descriptions (list), "
                "eligibility_requirements, submission_deadline, evaluation_criteria (list), "
                "important_constraints (list), official_source_links (list), "
                "extracted_fields (list of {field_name, value, extraction_type: 'explicit'|'inferred', source_location, confidence}), "
                "uncertainties (list), extraction_confidence (0..1). "
                "If text is blurry or missing, set extraction_confidence low and list uncertainties. Never invent a theme."
            )
            try:
                resp = client.chat.completions.create(
                    model=self.settings.hacklens_vision_model,
                    messages=[
                        {
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                            ],
                        }
                    ],
                    temperature=0.0,
                    max_tokens=1500,
                )
                raw_json = resp.choices[0].message.content or "{}"
                # Extract JSON block if wrapped in markdown fences
                match = re.search(r"\{.*\}", raw_json, re.DOTALL)
                parsed = _LLMDocumentSummary.model_validate_json(match.group(0) if match else raw_json)
                self._merge_summary_into_result(parsed, img.filename, result)
            except Exception as exc:
                logger.warning("Vision extraction failed for %s: %s", img.filename, exc)
                result.uncertainties.append(f"Could not visually parse '{img.filename}': {exc}")

    def _process_pdf_chunks(
        self,
        pdf_chunks: list[tuple[str, int, str]],
        result: DocumentExtractionResult,
    ) -> None:
        if self.llm_client and self.llm_client.is_configured:
            try:
                combined = "\n\n".join(
                    f"[{fname} | Page {pg}]\n{txt[:1800]}" for fname, pg, txt in pdf_chunks[:8]
                )
                parsed = self.llm_client.invoke_structured(
                    _LLMDocumentSummary,
                    system_prompt=(
                        "You are HackLens AI's Document Intelligence Engine. "
                        "Extract structured hackathon facts from the uploaded PDF pages. "
                        "Distinguish 'explicit' facts directly stated in the text from 'inferred' interpretations. "
                        "Always cite the exact Page N in source_location. Never invent missing facts."
                    ),
                    user_prompt=combined,
                )
                first_file = pdf_chunks[0][0]
                self._merge_summary_into_result(parsed, first_file, result)
                return
            except Exception as exc:
                logger.warning("LLM PDF extraction fallback triggered: %s", exc)

        # Deterministic fallback parser for PDF text
        self._heuristic_pdf_extract(pdf_chunks, result)

    @staticmethod
    def _heuristic_pdf_extract(
        pdf_chunks: list[tuple[str, int, str]],
        result: DocumentExtractionResult,
    ) -> None:
        all_links: list[str] = []
        for fname, pg, txt in pdf_chunks:
            loc = f"Page {pg}"
            links = _URL_RE.findall(txt)
            all_links.extend(links)
            for m in _DEADLINE_RE.finditer(txt):
                val = m.group(1).strip()
                if not result.submission_deadline:
                    result.submission_deadline = val
                    result.extracted_fields.append(
                        ExtractedField(
                            field_name="submission_deadline",
                            value=val,
                            extraction_type="explicit",
                            source_filename=fname,
                            source_location=loc,
                            confidence=0.75,
                        )
                    )
            for line in re.split(r"[\n\r]+|(?<=\.)\s+", txt):
                low = line.lower()
                tm = _NUMBERED_TRACK_RE.match(line)
                if tm:
                    track_val = tm.group(1).strip()
                    if track_val not in result.competition_tracks:
                        result.competition_tracks.append(track_val)
                if "theme:" in low or "official theme" in low:
                    val = line.split(":", 1)[-1].strip()[:160]
                    if val and not result.official_theme:
                        result.official_theme = val
                        result.extracted_fields.append(
                            ExtractedField(
                                field_name="official_theme",
                                value=val,
                                extraction_type="explicit",
                                source_filename=fname,
                                source_location=loc,
                                confidence=0.80,
                            )
                        )
                elif "organizer:" in low or "organized by" in low:
                    val = line.split(":", 1)[-1].strip()[:120]
                    if val and not result.organizer:
                        result.organizer = val
                        result.extracted_fields.append(
                            ExtractedField(
                                field_name="organizer",
                                value=val,
                                extraction_type="explicit",
                                source_filename=fname,
                                source_location=loc,
                                confidence=0.75,
                            )
                        )
                elif "hackathon" in low and len(line.strip()) < 100 and not result.hackathon_name:
                    result.hackathon_name = line.strip()
                    result.extracted_fields.append(
                        ExtractedField(
                            field_name="hackathon_name",
                            value=line.strip(),
                            extraction_type="inferred",
                            source_filename=fname,
                            source_location=loc,
                            confidence=0.60,
                        )
                    )

        result.official_source_links = list(dict.fromkeys(all_links))[:10]
        if result.official_theme or result.competition_tracks:
            result.extraction_confidence = max(result.extraction_confidence, 0.72)
        elif pdf_chunks:
            result.extraction_confidence = max(result.extraction_confidence, 0.35)

    @staticmethod
    def _merge_summary_into_result(
        parsed: _LLMDocumentSummary,
        filename: str,
        result: DocumentExtractionResult,
    ) -> None:
        result.hackathon_name = result.hackathon_name or parsed.hackathon_name
        result.organizer = result.organizer or parsed.organizer
        result.official_theme = result.official_theme or parsed.official_theme
        result.eligibility_requirements = result.eligibility_requirements or parsed.eligibility_requirements
        result.submission_deadline = result.submission_deadline or parsed.submission_deadline
        result.competition_tracks = list(dict.fromkeys(result.competition_tracks + parsed.competition_tracks))
        result.technical_domains_mentioned = list(
            dict.fromkeys(result.technical_domains_mentioned + parsed.technical_domains_mentioned)
        )
        result.problem_descriptions = list(
            dict.fromkeys(result.problem_descriptions + parsed.problem_descriptions)
        )
        result.evaluation_criteria = list(
            dict.fromkeys(result.evaluation_criteria + parsed.evaluation_criteria)
        )
        result.important_constraints = list(
            dict.fromkeys(result.important_constraints + parsed.important_constraints)
        )
        result.official_source_links = list(
            dict.fromkeys(result.official_source_links + parsed.official_source_links)
        )
        result.uncertainties = list(dict.fromkeys(result.uncertainties + parsed.uncertainties))
        for f in parsed.extracted_fields:
            result.extracted_fields.append(
                ExtractedField(
                    field_name=f.field_name,
                    value=f.value,
                    extraction_type=f.extraction_type,
                    source_filename=filename,
                    source_location=f.source_location,
                    confidence=f.confidence,
                )
            )
        result.extraction_confidence = max(result.extraction_confidence, parsed.extraction_confidence)

    @staticmethod
    def detect_discrepancies(
        manual_name: str,
        manual_theme: str,
        extraction: DocumentExtractionResult,
    ) -> list[ThemeDiscrepancy]:
        """Highlight disagreements between manual user input and uploaded document extraction."""
        discrepancies: list[ThemeDiscrepancy] = []
        if manual_theme.strip() and extraction.official_theme:
            m_tokens = set(re.findall(r"[a-z0-9]{3,}", manual_theme.lower()))
            d_tokens = set(re.findall(r"[a-z0-9]{3,}", extraction.official_theme.lower()))
            overlap = len(m_tokens & d_tokens) / max(1, len(m_tokens | d_tokens))
            if overlap < 0.35:
                discrepancies.append(
                    ThemeDiscrepancy(
                        field="hackathon_theme",
                        manual_value=manual_theme.strip(),
                        document_value=extraction.official_theme,
                    )
                )
        if manual_name.strip() and extraction.hackathon_name:
            if manual_name.strip().lower() not in extraction.hackathon_name.lower() and extraction.hackathon_name.lower() not in manual_name.strip().lower():
                discrepancies.append(
                    ThemeDiscrepancy(
                        field="hackathon_name",
                        manual_value=manual_name.strip(),
                        document_value=extraction.hackathon_name,
                    )
                )
        return discrepancies

"""Resilient Multimodal Document Intelligence Engine (OCR + Vision + PDF)."""

from __future__ import annotations

import base64
import io
import logging
import re
from dataclasses import dataclass
from typing import Any

import numpy as np
from groq import Groq
from PIL import Image
from pydantic import BaseModel, Field
from pypdf import PdfReader

from hacklens.config import Settings, get_settings
from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import (
    DocumentExtractionResult,
    ExtractedCompetitionMaterial,
    ExtractedField,
    ThemeDiscrepancy,
    ThemeOption,
    UploadedMaterial,
)
from hacklens.tools.extract import sanitize_untrusted_text

logger = logging.getLogger(__name__)

_URL_RE = re.compile(r"(?:https?://)?[a-zA-Z0-9\-]+(?:\.[a-zA-Z0-9\-]+)+(?:/[^\s\)\]>\"']*)?")
_DEADLINE_RE = re.compile(
    r"(?:deadline|submit(?:\s+your\s+idea)?\s+by|last date|closing date|due)\s*[:\-]?\s*([A-Za-z0-9, /\-]{4,40})",
    re.IGNORECASE,
)
_NUMBERED_TRACK_RE = re.compile(
    r"^\s*(?:theme|track|option)?\s*0?(\d+)[\.\):\-]?\s+([A-Za-z][A-Za-z0-9\s,&'/\-]{3,100})$",
    re.IGNORECASE,
)
_THEME_HEADER_RE = re.compile(r"^\s*(?:theme|track|option)\s*0?(\d+)\s*[:\-]?\s*(.*)$", re.IGNORECASE)


@dataclass
class UploadedFilePayload:
    filename: str
    mime_type: str
    data: bytes


class _LLMThemeOption(BaseModel):
    option_number: int
    exact_theme_title: str
    theme_description: str = ""
    supporting_text: str = ""
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)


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
    theme_options: list[_LLMThemeOption] = Field(default_factory=list)
    competition_tracks: list[str] = Field(default_factory=list)
    technical_domains_mentioned: list[str] = Field(default_factory=list)
    problem_descriptions: list[str] = Field(default_factory=list)
    event_details: str = ""
    eligibility_requirements: str | None = None
    submission_deadline: str | None = None
    evaluation_criteria: list[str] = Field(default_factory=list)
    important_constraints: list[str] = Field(default_factory=list)
    official_source_links: list[str] = Field(default_factory=list)
    extracted_fields: list[_LLMExtractedDatum] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    extraction_confidence: float = Field(default=0.6, ge=0.0, le=1.0)


class DocumentIntelligenceEngine:
    """Extracts themes and competition metadata from ANY hackathon poster, screenshot, or PDF."""

    _cached_vision_models: set[str] | None = None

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
        """Analyze uploaded posters, screenshots, and PDFs (official or unofficial)."""
        materials: list[UploadedMaterial] = []
        pdf_chunks: list[tuple[str, int, str]] = []
        image_files: list[UploadedFilePayload] = []

        for f in files:
            is_pdf = f.mime_type == "application/pdf" or f.filename.lower().endswith(".pdf")
            if is_pdf:
                pages, page_count = self._extract_pdf_pages(f.data)
                excerpt = sanitize_untrusted_text(" ".join(pages), max_chars=1200)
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
                if not pdf_chunks:
                    result_uncertainties = [f"PDF '{f.filename}' contained no extractable text."]
                else:
                    result_uncertainties = []
            else:
                materials.append(
                    UploadedMaterial(
                        filename=f.filename,
                        mime_type=f.mime_type or "image/png",
                        size_bytes=len(f.data),
                        page_count=1,
                        raw_text_excerpt="[Image uploaded for OCR + Vision extraction]",
                    )
                )
                image_files.append(f)
                result_uncertainties = []

        result = DocumentExtractionResult(materials=materials)

        if image_files:
            self._process_images(image_files, result)

        if pdf_chunks:
            self._process_pdf_chunks(pdf_chunks, result)

        # Deduplicate theme_options by option_number / exact_theme_title
        seen_titles: set[str] = set()
        deduped_opts: list[ThemeOption] = []
        for opt in sorted(result.theme_options, key=lambda o: o.option_number):
            key = opt.exact_theme_title.strip().lower()
            if key and key not in seen_titles:
                seen_titles.add(key)
                deduped_opts.append(opt)
                if opt.exact_theme_title not in result.competition_tracks:
                    result.competition_tracks.append(opt.exact_theme_title)
        result.theme_options = deduped_opts

        if not result.official_theme and len(result.theme_options) == 1:
            result.official_theme = result.theme_options[0].exact_theme_title

        has_any_theme = bool(result.official_theme or result.theme_options or result.competition_tracks)
        if not has_any_theme and not manual_theme.strip():
            result.needs_clarification = True
            result.clarification_prompt = (
                "Could not clearly read a hackathon theme from the uploaded file. "
                "Please clarify or type the theme name, or upload a clearer image/PDF."
            )
            result.uncertainties.append("Theme text could not be identified with sufficient confidence.")

        result.discrepancies = self.detect_discrepancies(
            manual_name=manual_name,
            manual_theme=manual_theme,
            extraction=result,
        )
        return result

    def _run_image_ocr(self, image_bytes: bytes) -> tuple[str, list[dict[str, Any]]]:
        """Run RapidOCR on image bytes and return layout-ordered text + bounding-box items."""
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore[import-not-found]

            img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
            arr = np.array(img)
            ocr = RapidOCR()
            res, _ = ocr(arr)
            if not res:
                return "", []

            items: list[dict[str, Any]] = []
            for entry in res:
                box, text, conf = entry[0], str(entry[1]).strip(), float(entry[2])
                if not text:
                    continue
                xs = [pt[0] for pt in box]
                ys = [pt[1] for pt in box]
                items.append(
                    {
                        "text": text,
                        "conf": conf,
                        "x_min": min(xs),
                        "x_max": max(xs),
                        "y_min": min(ys),
                        "y_max": max(ys),
                        "cx": sum(xs) / len(xs),
                        "cy": sum(ys) / len(ys),
                    }
                )
            # Sort top-to-bottom, left-to-right
            items.sort(key=lambda it: (round(it["y_min"] / 20), it["x_min"]))
            full_text = "\n".join(it["text"] for it in items)
            return full_text, items
        except Exception as exc:
            logger.warning("RapidOCR extraction failed internally: %s", exc)
            return "", []

    def _is_vision_model_available(self, client: Groq, model_id: str) -> bool:
        """Check whether the configured GROQ_VISION_MODEL exists and is accessible."""
        if not model_id.strip():
            return False
        if self._cached_vision_models is not None:
            return model_id in self._cached_vision_models
        try:
            models = client.models.list().data
            self._cached_vision_models = {m.id for m in models}
            return model_id in self._cached_vision_models
        except Exception as exc:
            logger.warning("Could not validate Groq vision model list: %s", exc)
            return False

    def _process_images(
        self,
        image_files: list[UploadedFilePayload],
        result: DocumentExtractionResult,
    ) -> None:
        for img in image_files[:4]:
            # Step 1: Always run local OCR first so we have visible text & bounding boxes
            ocr_text, ocr_items = self._run_image_ocr(img.data)
            extraction_method = "ocr"

            # Step 2: Optional Groq Vision model (only if GROQ_VISION_MODEL is configured & accessible)
            vision_parsed: _LLMDocumentSummary | None = None
            vision_model = self.settings.groq_vision_model.strip()
            if self.settings.has_groq and vision_model:
                try:
                    client = Groq(api_key=self.settings.groq_api_key, timeout=20.0)
                    if self._is_vision_model_available(client, vision_model):
                        b64 = base64.b64encode(img.data).decode("ascii")
                        mime = img.mime_type or "image/png"
                        resp = client.chat.completions.create(
                            model=vision_model,
                            messages=[
                                {
                                    "role": "user",
                                    "content": [
                                        {
                                            "type": "text",
                                            "text": (
                                                "Extract hackathon_name, organizer, official_theme, "
                                                "theme_options (list of {option_number, exact_theme_title, theme_description, supporting_text, confidence}), "
                                                "submission_deadline, official_source_links, and extraction_confidence from this poster as JSON."
                                            ),
                                        },
                                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                                    ],
                                }
                            ],
                            temperature=0.0,
                            max_tokens=1500,
                        )
                        raw_json = resp.choices[0].message.content or "{}"
                        match = re.search(r"\{.*\}", raw_json, re.DOTALL)
                        vision_parsed = _LLMDocumentSummary.model_validate_json(match.group(0) if match else raw_json)
                        extraction_method = "hybrid" if ocr_text else "vision"
                    else:
                        logger.info("Configured GROQ_VISION_MODEL '%s' unavailable; using OCR pipeline.", vision_model)
                except Exception as exc:
                    # Record provider error internally; NEVER expose raw API error to user
                    logger.warning("Groq vision inference failed for '%s', continuing with OCR: %s", img.filename, exc)

            if vision_parsed is not None:
                self._merge_summary_into_result(vision_parsed, img.filename, result, page_ref="Poster Image")

            # Step 3: Structure OCR text (layout-aware parser + Groq text LLM if configured)
            if ocr_text:
                # Update material excerpt with actual OCR text
                for mat in result.materials:
                    if mat.filename == img.filename:
                        mat.raw_text_excerpt = sanitize_untrusted_text(ocr_text, max_chars=1200)

                ocr_summary = self._structure_ocr_text(ocr_text, ocr_items)
                self._merge_summary_into_result(ocr_summary, img.filename, result, page_ref="Poster OCR")

                result.structured_materials.append(
                    ExtractedCompetitionMaterial(
                        document_type="poster_image",
                        extracted_text=sanitize_untrusted_text(ocr_text, max_chars=4000),
                        hackathon_name=result.hackathon_name,
                        organizer_name=result.organizer,
                        theme_options=list(result.theme_options),
                        competition_tracks=list(result.competition_tracks),
                        submission_deadline=result.submission_deadline,
                        extraction_method=extraction_method,
                        extraction_confidence=result.extraction_confidence,
                        page_references=["Poster Frame"],
                    )
                )

    def _structure_ocr_text(
        self,
        ocr_text: str,
        ocr_items: list[dict[str, Any]],
    ) -> _LLMDocumentSummary:
        """Parse OCR text into structured themes (using layout clustering + optional Groq text LLM)."""
        # Deterministic spatial/layout extraction first (handles 2-column posters like RCAI 2027)
        spatial_themes = self._extract_spatial_themes_from_boxes(ocr_items)

        if self.llm_client and self.llm_client.is_configured:
            try:
                layout_hint = ""
                if spatial_themes:
                    layout_hint = "\nDetected spatial theme blocks:\n" + "\n".join(
                        f"- Theme {t.option_number}: {t.exact_theme_title}" for t in spatial_themes
                    )
                parsed = self.llm_client.invoke_structured(
                    _LLMDocumentSummary,
                    system_prompt=(
                        "You are HackLens AI's Document Intelligence Parser. "
                        "Given raw OCR text from a hackathon poster or screenshot, extract exact competition metadata "
                        "and numbered theme_options ({option_number, exact_theme_title, supporting_text}). "
                        "Do NOT invent themes not present in the OCR text."
                    ),
                    user_prompt=f"OCR Text:\n{ocr_text[:3500]}{layout_hint}",
                    fast=True,
                )
                # Ensure spatial themes are preserved if LLM missed any
                if spatial_themes and not parsed.theme_options:
                    parsed.theme_options = [
                        _LLMThemeOption(
                            option_number=t.option_number,
                            exact_theme_title=t.exact_theme_title,
                            supporting_text=t.supporting_text,
                            confidence=t.confidence,
                        )
                        for t in spatial_themes
                    ]
                parsed.extraction_confidence = max(parsed.extraction_confidence, 0.82 if parsed.theme_options else 0.55)
                return parsed
            except Exception as exc:
                logger.warning("LLM OCR structuring fallback triggered: %s", exc)

        # Pure deterministic OCR fallback
        summary = _LLMDocumentSummary(
            theme_options=[
                _LLMThemeOption(
                    option_number=t.option_number,
                    exact_theme_title=t.exact_theme_title,
                    supporting_text=t.supporting_text,
                    confidence=t.confidence,
                )
                for t in spatial_themes
            ],
            competition_tracks=[t.exact_theme_title for t in spatial_themes],
            official_source_links=list(dict.fromkeys(_URL_RE.findall(ocr_text)))[:8],
            extraction_confidence=0.80 if spatial_themes else 0.45,
        )
        for line in ocr_text.splitlines():
            low = line.lower()
            if ("presents" in low or "nit " in low or "iit " in low or "university" in low) and not summary.organizer:
                summary.organizer = line.strip()
            if ("hackathon" in low or "rcai" in low) and len(line.strip()) < 80 and not summary.hackathon_name:
                summary.hackathon_name = line.strip()
            dm = _DEADLINE_RE.search(line)
            if dm and not summary.submission_deadline:
                summary.submission_deadline = dm.group(1).strip()
        return summary

    @staticmethod
    def _extract_spatial_themes_from_boxes(ocr_items: list[dict[str, Any]]) -> list[ThemeOption]:
        """Group multi-line theme text under 'THEME 01' / 'THEME 02' headers using bounding boxes."""
        if not ocr_items:
            return []

        headers: list[tuple[int, dict[str, Any]]] = []
        for it in ocr_items:
            m = _THEME_HEADER_RE.match(it["text"])
            if m:
                headers.append((int(m.group(1)), it))

        if not headers:
            return []

        # Determine horizontal column bands for each header
        headers.sort(key=lambda h: (h[0], h[1]["x_min"]))
        themes: list[ThemeOption] = []

        for idx, (opt_num, h_box) in enumerate(headers):
            # Inline text after "THEME 01:" if present
            inline = _THEME_HEADER_RE.match(h_box["text"]).group(2).strip()
            # Estimate column x-bounds using midpoint to neighboring headers on similar y
            same_row_headers = [
                hb for _, hb in headers if abs(hb["cy"] - h_box["cy"]) < 80
            ]
            same_row_headers.sort(key=lambda hb: hb["x_min"])
            pos = next((i for i, hb in enumerate(same_row_headers) if hb is h_box), 0)
            left_bound = (
                (same_row_headers[pos - 1]["x_max"] + h_box["x_min"]) / 2
                if pos > 0
                else 0.0
            )
            right_bound = (
                (h_box["x_max"] + same_row_headers[pos + 1]["x_min"]) / 2
                if pos + 1 < len(same_row_headers)
                else 1e9
            )

            # Collect lines directly below the header within the column band and y-window
            y_start = h_box["y_max"] - 5
            y_end = h_box["y_max"] + 180
            body_lines: list[str] = [inline] if inline else []
            for it in ocr_items:
                if it is h_box:
                    continue
                if y_start <= it["cy"] <= y_end and left_bound <= it["cx"] <= right_bound:
                    if _THEME_HEADER_RE.match(it["text"]):
                        continue
                    # Stop if we hit numeric metadata cards (e.g. "3-4", "24 hrs", "1.75 LAKH")
                    if re.match(r"^\d+[\-\u2013]\d+$|^\d+\s*hrs|^top\s+\d+", it["text"].lower()):
                        break
                    body_lines.append(it["text"])

            title = re.sub(r"-\s+", "-", " ".join(body_lines)).strip()
            if title:
                themes.append(
                    ThemeOption(
                        option_number=opt_num,
                        exact_theme_title=title,
                        supporting_text=f"{h_box['text']}: {title}",
                        page_reference="Poster Frame",
                        confidence=round(h_box["conf"], 2),
                    )
                )
        return themes

    def _extract_pdf_pages(self, data: bytes) -> tuple[list[str], int]:
        """Extract text from PDF pages preserving line breaks; run OCR on scanned page images."""
        try:
            reader = PdfReader(io.BytesIO(data))
            pages: list[str] = []
            for page in reader.pages:
                raw_txt = page.extract_text() or ""
                # Preserve newlines for track/heading parsing while stripping control/injection chars
                lines = [sanitize_untrusted_text(ln, max_chars=500) for ln in raw_txt.splitlines()]
                txt = "\n".join(ln for ln in lines if ln)[:4000]
                if not txt.strip() and getattr(page, "images", None):
                    ocr_parts: list[str] = []
                    for img_obj in page.images[:2]:
                        ocr_txt, _ = self._run_image_ocr(img_obj.data)
                        if ocr_txt:
                            ocr_parts.append(ocr_txt)
                    txt = "\n".join(ocr_parts)[:4000]
                pages.append(txt)
            return pages, len(reader.pages)
        except Exception as exc:
            logger.warning("PDF extraction failed: %s", exc)
            return [], 0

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
                        "Extract structured hackathon facts and numbered theme_options from the uploaded PDF pages. "
                        "Distinguish 'explicit' facts from 'inferred' interpretations. Never invent missing facts."
                    ),
                    user_prompt=combined,
                )
                self._merge_summary_into_result(parsed, pdf_chunks[0][0], result, page_ref="Page 1")
                return
            except Exception as exc:
                logger.warning("LLM PDF extraction fallback triggered: %s", exc)

        self._heuristic_pdf_extract(pdf_chunks, result)

    @staticmethod
    def _heuristic_pdf_extract(
        pdf_chunks: list[tuple[str, int, str]],
        result: DocumentExtractionResult,
    ) -> None:
        all_links: list[str] = []
        for fname, pg, txt in pdf_chunks:
            loc = f"Page {pg}"
            all_links.extend(_URL_RE.findall(txt))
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
            for line in txt.splitlines():
                low = line.lower()
                tm = _NUMBERED_TRACK_RE.match(line)
                if tm:
                    opt_num = int(tm.group(1))
                    track_val = tm.group(2).strip()
                    result.theme_options.append(
                        ThemeOption(
                            option_number=opt_num,
                            exact_theme_title=track_val,
                            supporting_text=line.strip(),
                            page_reference=loc,
                            confidence=0.80,
                        )
                    )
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

        result.official_source_links = list(dict.fromkeys(all_links))[:10]
        if result.official_theme or result.theme_options:
            result.extraction_confidence = max(result.extraction_confidence, 0.75)
        elif pdf_chunks:
            result.extraction_confidence = max(result.extraction_confidence, 0.35)

    @staticmethod
    def _merge_summary_into_result(
        parsed: _LLMDocumentSummary,
        filename: str,
        result: DocumentExtractionResult,
        page_ref: str = "Document",
    ) -> None:
        result.hackathon_name = result.hackathon_name or parsed.hackathon_name
        result.organizer = result.organizer or parsed.organizer
        result.official_theme = result.official_theme or parsed.official_theme
        result.eligibility_requirements = result.eligibility_requirements or parsed.eligibility_requirements
        result.submission_deadline = result.submission_deadline or parsed.submission_deadline
        for to in parsed.theme_options:
            result.theme_options.append(
                ThemeOption(
                    option_number=to.option_number,
                    exact_theme_title=to.exact_theme_title,
                    theme_description=to.theme_description,
                    supporting_text=to.supporting_text,
                    page_reference=page_ref,
                    confidence=to.confidence,
                )
            )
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

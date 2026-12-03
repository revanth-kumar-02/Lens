"""ThemeResolver: Separates user intent, ordinal references, and actual theme content."""

from __future__ import annotations

import logging
import re
from pydantic import BaseModel, Field

from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import DocumentExtractionResult, ThemeResolution

logger = logging.getLogger(__name__)

_ORDINAL_WORDS = {
    "first": 1, "1st": 1, "one": 1,
    "second": 2, "2nd": 2, "two": 2,
    "third": 3, "3rd": 3, "three": 3,
    "fourth": 4, "4th": 4, "four": 4,
    "fifth": 5, "5th": 5, "five": 5,
    "sixth": 6, "6th": 6, "six": 6,
}

_ORDINAL_PATTERN = re.compile(
    r"\b(?:(first|1st|second|2nd|third|3rd|fourth|4th|fifth|5th|sixth|6th)\s+(?:theme|track|option|one)|"
    r"(?:theme|track|option)\s*#?\s*([1-6]|one|two|three|four|five|six))\b",
    re.IGNORECASE,
)

_CORRECTION_MARKERS = ("actually", "instead", "change to", "switch to", "i meant", "correction")
_FOLLOWUP_INSTRUCTION_MARKERS = (
    "this theme", "for this", "selected theme", "above theme",
    "find problem statements", "start discovery", "search for problems",
    "investigate this", "compare", "generate blueprint",
)
_CONVERSATIONAL_PREFIXES = (
    r"^my\s+(?:hackathon\s+)?theme\s+is\s+",
    r"^the\s+(?:hackathon\s+)?theme\s+is\s+",
    r"^i(?:'m|\s+am)\s+participating\s+in\s+(?:a\s+)?hackathon\s+(?:about|on|for)\s+",
    r"^find\s+(?:me\s+)?(?:interesting\s+)?(?:indian\s+)?hackathon\s+problem\s+statements\s+(?:around|about|on|for)\s+",
    r"^i\s+want\s+to\s+work\s+on\s+",
    r"^please\s+(?:find|research|investigate)\s+",
)
_CONVERSATIONAL_SUFFIXES = (
    r"\s+and\s+can\s+you\s+find.*$",
    r"\s+can\s+you\s+find.*$",
    r"\s+please\s+find.*$",
)


class _LLMIntentParse(BaseModel):
    detected_intent: str  # explicit_theme | select_option | find_problems | correct_theme | clarify
    selected_option_index: int | None = None
    extracted_explicit_theme: str | None = None
    resolution_confidence: float = Field(default=0.8, ge=0.0, le=1.0)


def collect_theme_options(doc: DocumentExtractionResult | None) -> list[str]:
    """Build an ordered, deduplicated list of candidate themes/tracks from uploaded materials."""
    if doc is None:
        return []
    candidates: list[str] = []
    for opt in sorted(doc.theme_options, key=lambda o: o.option_number):
        clean = opt.exact_theme_title.strip()
        if clean and clean not in candidates:
            candidates.append(clean)
    for t in doc.competition_tracks:
        clean = t.strip()
        if clean and clean not in candidates:
            candidates.append(clean)
    if doc.official_theme:
        clean = doc.official_theme.strip()
        if clean and clean not in candidates:
            candidates.append(clean)
    for d in doc.technical_domains_mentioned:
        clean = d.strip()
        if clean and clean not in candidates:
            candidates.append(clean)
    return candidates


def _parse_ordinal_index(text: str) -> int | None:
    m = _ORDINAL_PATTERN.search(text)
    if not m:
        return None
    tok = (m.group(1) or m.group(2) or "").strip().lower()
    if tok.isdigit():
        return int(tok)
    return _ORDINAL_WORDS.get(tok)


def _strip_conversational_framing(text: str) -> str:
    cleaned = text.strip()
    for pat in _CONVERSATIONAL_PREFIXES:
        cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
    for pat in _CONVERSATIONAL_SUFFIXES:
        cleaned = re.sub(pat, "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = cleaned.strip(" .?!\"'")
    return cleaned


class ThemeResolver:
    """Resolves user messages + uploaded material options into a validated ThemeResolution."""

    def __init__(self, llm_client: BudgetedGroqClient | None = None) -> None:
        self.llm_client = llm_client

    def resolve(
        self,
        user_message: str,
        extracted_options: list[str] | None = None,
        prior_selected_theme: str | None = None,
        uploaded_filenames: list[str] | None = None,
        extraction_confidence: float = 0.0,
    ) -> ThemeResolution:
        msg = user_message.strip()
        low = msg.lower()
        options = list(extracted_options or [])
        files = list(uploaded_filenames or [])

        # 1. Check for ordinal reference ("2nd theme", "third track", "option 2")
        opt_idx = _parse_ordinal_index(msg)
        is_correction = any(k in low for k in _CORRECTION_MARKERS)

        if opt_idx is not None:
            if not options:
                logger.warning("Theme resolution failed: ordinal %d requested without extracted options.", opt_idx)
                return ThemeResolution(
                    original_user_message=msg,
                    detected_intent="correct_theme" if is_correction else "select_option",
                    uploaded_material_references=files,
                    extracted_theme_options=[],
                    selected_option_index=opt_idx,
                    selected_theme=None,
                    selection_method="Unresolved",
                    selection_source="Unresolved",
                    extraction_confidence=extraction_confidence,
                    resolution_confidence=0.1,
                    requires_clarification=True,
                    clarification_reason=(
                        f"You referred to option #{opt_idx}, but no theme list was extracted from an uploaded poster or PDF. "
                        "Please upload the poster/document again or type the exact theme name."
                    ),
                )
            if opt_idx < 1 or opt_idx > len(options):
                logger.warning("Theme resolution failed: index %d out of bounds for %d options.", opt_idx, len(options))
                return ThemeResolution(
                    original_user_message=msg,
                    detected_intent="correct_theme" if is_correction else "select_option",
                    uploaded_material_references=files,
                    extracted_theme_options=options,
                    selected_option_index=opt_idx,
                    selected_theme=None,
                    selection_method="Unresolved",
                    selection_source="Uploaded poster",
                    extraction_confidence=extraction_confidence,
                    resolution_confidence=0.2,
                    requires_clarification=True,
                    clarification_reason=(
                        f"Option #{opt_idx} does not exist. Extracted options are: "
                        + ", ".join(f"{i+1}. {o}" for i, o in enumerate(options))
                    ),
                )

            chosen = options[opt_idx - 1]
            return ThemeResolution(
                original_user_message=msg,
                detected_intent="correct_theme" if is_correction else "select_option",
                uploaded_material_references=files,
                extracted_theme_options=options,
                selected_option_index=opt_idx,
                selected_theme=chosen,
                selection_method="User correction" if is_correction else f"Option {opt_idx}",
                selection_source="Uploaded poster" if files else "Conversation reference",
                extraction_confidence=extraction_confidence,
                resolution_confidence=0.95,
                requires_clarification=False,
            )

        # 1b. Check if user referred to one of the extracted options by name (e.g. "I want the digital privacy theme")
        if options and msg:
            msg_tokens = {t.lower() for t in re.findall(r"[A-Za-z0-9]{3,}", msg) if t.lower() not in {"theme", "want", "use", "the", "for", "select", "selected", "track", "option"}}
            best_opt: str | None = None
            best_idx: int | None = None
            best_score = 0.0
            for idx, opt in enumerate(options, start=1):
                opt_tokens = {t.lower() for t in re.findall(r"[A-Za-z0-9]{3,}", opt)}
                if not opt_tokens or not msg_tokens:
                    continue
                overlap = len(msg_tokens & opt_tokens) / len(msg_tokens)
                if overlap >= 0.5 and overlap > best_score:
                    best_score = overlap
                    best_opt = opt
                    best_idx = idx
            if best_opt is not None:
                return ThemeResolution(
                    original_user_message=msg,
                    detected_intent="select_option",
                    uploaded_material_references=files,
                    extracted_theme_options=options,
                    selected_option_index=best_idx,
                    selected_theme=best_opt,
                    selection_method="Name match",
                    selection_source="Uploaded poster" if files else "Conversation reference",
                    extraction_confidence=extraction_confidence,
                    resolution_confidence=0.90,
                    requires_clarification=False,
                )

        # 2. Check for follow-up instruction referencing an already selected theme
        if prior_selected_theme and any(m in low for m in _FOLLOWUP_INSTRUCTION_MARKERS):
            return ThemeResolution(
                original_user_message=msg,
                detected_intent="find_problems",
                uploaded_material_references=files,
                extracted_theme_options=options,
                selected_theme=prior_selected_theme,
                selection_method="Previous approved theme",
                selection_source="Conversation reference",
                extraction_confidence=extraction_confidence,
                resolution_confidence=0.92,
                requires_clarification=False,
            )

        # 3. Extract explicit theme (via LLM structured output when available, else clean regex strip)
        extracted_explicit: str | None = None
        detected_intent = "explicit_theme"
        res_conf = 0.85

        if self.llm_client and self.llm_client.is_configured and msg:
            try:
                parsed = self.llm_client.invoke_structured(
                    _LLMIntentParse,
                    system_prompt=(
                        "Classify the user's intent and extract ONLY the hackathon theme phrase if explicitly provided. "
                        "Never copy conversational filler like 'can you find me problem statements' into extracted_explicit_theme. "
                        "If the user is only asking a follow-up question or instruction without naming a new theme, set detected_intent='find_problems' and extracted_explicit_theme=null."
                    ),
                    user_prompt=(
                        f"User message: {msg}\n"
                        f"Prior selected theme: {prior_selected_theme or 'None'}\n"
                        f"Extracted poster options: {options}"
                    ),
                    fast=True,
                )
                detected_intent = parsed.detected_intent
                extracted_explicit = parsed.extracted_explicit_theme
                res_conf = parsed.resolution_confidence
            except Exception as exc:
                logger.warning("LLM intent parse fallback: %s", exc)

        if extracted_explicit is None and msg:
            stripped = _strip_conversational_framing(msg)
            # If prior_selected_theme exists and the message is a short command/question without new domain nouns
            if prior_selected_theme and (msg.endswith("?") or len(stripped.split()) <= 2):
                return ThemeResolution(
                    original_user_message=msg,
                    detected_intent="find_problems",
                    uploaded_material_references=files,
                    extracted_theme_options=options,
                    selected_theme=prior_selected_theme,
                    selection_method="Previous approved theme",
                    selection_source="Conversation reference",
                    extraction_confidence=extraction_confidence,
                    resolution_confidence=0.85,
                    requires_clarification=False,
                )
            extracted_explicit = stripped

        # If options exist from an uploaded poster and user didn't name an explicit theme
        if not extracted_explicit and len(options) == 1:
            return ThemeResolution(
                original_user_message=msg,
                detected_intent="select_option",
                uploaded_material_references=files,
                extracted_theme_options=options,
                selected_option_index=1,
                selected_theme=options[0],
                selection_method="Option 1",
                selection_source="Uploaded poster",
                extraction_confidence=extraction_confidence,
                resolution_confidence=0.90,
                requires_clarification=False,
            )

        if not extracted_explicit and len(options) > 1:
            return ThemeResolution(
                original_user_message=msg,
                detected_intent="clarify",
                uploaded_material_references=files,
                extracted_theme_options=options,
                selected_theme=None,
                selection_method="Unresolved",
                selection_source="Uploaded poster",
                extraction_confidence=extraction_confidence,
                resolution_confidence=0.3,
                requires_clarification=True,
                clarification_reason="Multiple themes were found in the uploaded materials. Please specify which theme option you selected.",
            )

        if not extracted_explicit:
            return ThemeResolution(
                original_user_message=msg,
                detected_intent="clarify",
                uploaded_material_references=files,
                extracted_theme_options=options,
                selected_theme=None,
                selection_method="Unresolved",
                selection_source="Unresolved",
                extraction_confidence=extraction_confidence,
                resolution_confidence=0.1,
                requires_clarification=True,
                clarification_reason="Could not identify a hackathon theme. Please share the theme or upload a clearer poster.",
            )

        return ThemeResolution(
            original_user_message=msg,
            detected_intent=detected_intent,
            uploaded_material_references=files,
            extracted_theme_options=options,
            selected_theme=extracted_explicit,
            selection_method="Explicit theme",
            selection_source="User input",
            extraction_confidence=extraction_confidence,
            resolution_confidence=res_conf,
            requires_clarification=False,
        )

"""Research tool layer for HackLens AI."""

from hacklens.tools.extract import ContentExtractor, ExtractionOutcome, sanitize_untrusted_text
from hacklens.tools.registry import ToolPermissionError, ToolRegistry
from hacklens.tools.search import SearchBudgetExhaustedError, SearchResult, SearchService
from hacklens.tools.source_registry import (
    HACKATHON_SOURCES,
    HackathonSource,
    classify_source_provenance,
    classify_source_type,
)

__all__ = [
    "ContentExtractor",
    "ExtractionOutcome",
    "HACKATHON_SOURCES",
    "HackathonSource",
    "SearchBudgetExhaustedError",
    "SearchResult",
    "SearchService",
    "ToolPermissionError",
    "ToolRegistry",
    "classify_source_provenance",
    "classify_source_type",
    "sanitize_untrusted_text",
]

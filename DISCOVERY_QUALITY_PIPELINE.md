# HackLens AI — Discovery Quality Pipeline

## Architecture

Implemented in [discovery_quality.py](file:///d:/MySpace/Projects/Unfinished/Lens/src/hacklens/agents/discovery_quality.py) and wired directly into the existing LangGraph nodes in [nodes.py](file:///d:/MySpace/Projects/Unfinished/Lens/src/hacklens/graph/nodes.py):

```text
Raw Search Results
  → normalize_url() & clean_content_text() & clean_title()
  → strict_deduplicate_records()  [(normalized_source_url, SHA-256 content_hash)]
  → check_deterministic_noise() + screen_pdf_metadata()
  → classify_candidate_deterministic()
       ├── official_problem_statement
       ├── hackathon_event_page
       ├── rejected_noise
       └── ambiguous → classify_ambiguous_batch() (OpenRouter, temp=0, 6/batch)
  → score_query_relevance() (independent of classification & authenticity)
  → QualityAudit summary
```

## Root Causes Found & Fixed in Existing Graph Nodes

1. **`normalize_records`** previously appended rejected records into `problems` with `screening_passed=False`. It now runs deterministic noise filtering and content/title cleaning before admitting records into `problems` (keeping rejected entries inside `rejected_candidates` for debugging).
2. **`deduplicate_records`** previously compared raw URLs and silently merged distinct records by key. It now deduplicates strictly on `(normalized_source_url, sha256(normalized_content))`.
3. **`screen_candidates`** previously overwrote rejected records back to `screening_passed=True` when title/description length met basic thresholds. It now preserves `record_category == "rejected"` as `screening_passed=False`.

## Key Modules & Schemas (Pydantic v2)

- `CandidateClassification` — `category`, `confidence`, `reason`, `rejection_reason`
- `QualityProblemStatement` — `title`, `domain`, `ministry_or_organizer`, `problem_summary`, `source_url`, `source_type`, `classification_confidence`, `source_authenticity`, `evidence_text`, `content_hash`, `query_relevance`
- `QualityAudit` — `input_count`, `unique_count`, `duplicate_count`, `rejected_count`, `problem_statement_count`, `event_page_count`, `llm_processed_count`, `extraction_failure_count`, `rejection_counts`
- `classify_ambiguous_batch` — batches ambiguous candidates (6 per request, `temperature=0.0`) using the existing OpenRouter/Groq client without inventing metadata.

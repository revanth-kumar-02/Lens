# HackLens AI — Discovery Quality Audit (`run_79a8b21888c5`)

## Regression Dataset

- **Query:** `"Find Smart India Hackathon problem statements on precision agriculture, soil health, or rural water management using AI and IoT"`
- **Raw input count:** `21`

## Before vs. After (Deterministic Stage Only — 0 LLM Credits Spent)

| Metric | Before | After |
|---|---|---|
| Raw inputs | 21 | 21 |
| Unique `(normalized_url, SHA-256 hash)` | 21 | **20** |
| Exact duplicates dropped | 0 | **1** (`papjournals.com/.../530/451`) |
| Deterministically rejected noise | 0 | **5** (all 5 remaining known noisy items) |
| Official problem statements (deterministic) | mixed in 21 | **3** (rest sent to LLM batch stage) |
| Hackathon event / ambiguous pages | mixed in 21 | **12** |
| Extraction failures | unreported | **0** |

## Rejected Noise Breakdown

| Rejection Reason | Count | Example |
|---|---|---|
| `academic_journal_pdf` | 1 | `papjournals.com/.../530/451` (plus 1 duplicate dropped before screening) |
| `past_winners_news_article` | 1 | `iiit.ac.in/...won-a-hackathon-on-iot...` (`Skip to content CONTACT`) |
| `invalid_error_page_title` | 1 | `404 Not Found:Hackathon edition - 2026` |
| `winners_or_results_page` | 1 | `sih.gov.in/sih-2022-senior-final-result` |
| `submission_template` | 1 | `sih.gov.in/uploads/template/Anantha-Sirius...pdf` |

## Automated Test Verification

- `tests/test_discovery_quality.py`: **8 / 8 passed** (`1.49s`) covering:
  - URL normalization & tracking param stripping
  - Invalid title recovery (`451`, `404`, bare URL)
  - Strict `(normalized_url, sha256_content_hash)` deduplication rules
  - All 6 actual noisy examples from `run_79a8b21888c5`
  - Legitimate PS & event page classification
  - Independent query relevance scoring
  - Markdown & boilerplate cleaning
  - Batched OpenRouter LLM extraction & timeout resilience (mocked)

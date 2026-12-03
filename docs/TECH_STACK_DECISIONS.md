# HackLens AI — Technology Stack Decisions

## 1. Locked Baseline vs. Current Implementation

| Layer | Specification Baseline | Current Implementation | Rationale & Notes |
|---|---|---|---|
| **Language** | Python | Python 3.12+ | Mature ecosystem for LangGraph, Pydantic, and Streamlit. |
| **Orchestration** | LangGraph | `langgraph` + `Send()` + `SqliteSaver` | Supports parallel map-reduce fan-out, conditional replanning, and checkpoint recovery. |
| **LLM Inference** | Groq API (no local GPU) | `langchain-groq` + `groq` SDK | Fast cloud inference with two-tier model routing. |
| **Frontend** | Streamlit | `streamlit` (Linear × Editorial CSS) | Rapid multi-page research UI with native file upload and download actions. |
| **Validation** | Pydantic | Pydantic v2 (`pydantic`, `pydantic-settings`) | Strict runtime schema validation for LLM structured outputs and API contracts. |
| **Primary Search** | DuckDuckGo | `ddgs` via `DuckDuckGoProvider` | Zero-cost web search for routine discovery (not Instant Answer API). |
| **Secondary Search** | Tavily | `tavily-python` via `TavilyProvider` | Invoked conditionally by `SearchOrchestrator` when DDG yield/relevance is insufficient. |
| **Extraction** | BeautifulSoup / conditional Playwright | `httpx` + `BeautifulSoup` + Tavily Extract + conditional `Playwright` | 3-tier extraction in `extract.py`: Tavily Extract → static `httpx`+BS4 → Playwright only when a JS SPA shell is detected (`_detect_js_shell`). |
| **OCR / Vision** | Vision-capable models + PDF | `pypdf` + Groq Vision (`llama-4-scout-17b-16e-instruct`) | Per-page PDF provenance and poster/screenshot visual extraction. |
| **PDF Export** | `fpdf2` | `fpdf2` (`blueprint_pdf.py`) | Pure-Python PDF generation supporting cover page, TOC, `pdf.table()`, Mermaid block, and `Page X of Y` without ReportLab overhead. |
| **Database** | SQLite | SQLite WAL (`data/hacklens.db`) | Zero-ops local persistence separated from `checkpoints.db`, structured for future PostgreSQL migration. |

---

## 2. Groq Model Selection Strategy

| Role | Model | Why Selected |
|---|---|---|
| **Primary Reasoning & Structured Output** | `llama-3.3-70b-versatile` | High reliability on complex Pydantic structured outputs (`ThemeIntelligenceEngine`, `score_problem_statement`, `validate_solution_proposal`, `BlueprintGenerator`). |
| **High-Volume Parallel Fan-Out** | `llama-3.1-8b-instant` | Low latency and lower token cost for `InvestigationPlanner` and `DynamicAgentRunner` claim synthesis across batches up to 50 problems. |
| **Vision / Poster OCR** | `meta-llama/llama-4-scout-17b-16e-instruct` | Multimodal image understanding for hackathon posters and announcement screenshots. |

Every LLM call is wrapped in `BudgetedGroqClient` with `tenacity` exponential-backoff retries and deterministic heuristic fallbacks if API keys are missing or budgets are exhausted.

# HackLens AI

**Discover. Investigate. Validate. Compete.**

HackLens AI is an autonomous hackathon intelligence, validation, and technical blueprint platform built for developers and student teams targeting Indian hackathons (Smart India Hackathon, IIT/NIT hackathons, MyGov, Unstop, Devfolio, and corporate/startup innovation challenges).

Rather than relying on generic LLM opinions or a fixed roster of static agents, HackLens AI uses **LangGraph** to dynamically instantiate budget-bounded research workers, gather evidence with full source provenance, score opportunities against separate 100-point rubrics, and generate team-adapted, downloadable PDF implementation blueprints.

---

## Key Capabilities

- **Manual Input + Document Intelligence (`Discovery Studio`)**
  Enter a hackathon theme manually or upload posters, announcement screenshots (`PNG`, `JPG`, `WEBP`), and official guidelines (`PDF`). Extracts structured fields with page/region provenance, separates explicit facts from AI inferences, flags discrepancies between manual and document inputs, and pauses for human confirmation before discovery starts.
- **Autonomous Theme Intelligence (`FR-00`)**
  Semantically interprets the confirmed theme, derives non-hardcoded technical domains, subdomains, and keywords, allocates discovery budgets dynamically, and rejects off-theme candidates.
- **DuckDuckGo-Default + Conditional Tavily Search**
  Uses `ddgs` for routine web discovery and conditionally invokes **Tavily** only when result count, domain relevance, or source category coverage is insufficient—preventing unnecessary API consumption.
- **Conditional 3-Tier Web Extraction & Security**
  Extracts page content via Tavily Extract → `httpx` + `BeautifulSoup` → conditional `Playwright` (only when a JS-rendered SPA shell is detected), while sanitizing untrusted web text against indirect prompt injection.
- **Hybrid Dynamic Agent Orchestration**
  A 19-node LangGraph `StateGraph` (`build_hacklens_graph`) using `Send()` parallel fan-out, strict per-agent tool whitelisting (`ToolRegistry`), `ExecutionBudget` ceilings, gap-driven replanning, and SQLite checkpoint recovery (`SqliteSaver`).
- **Evidence-Backed Evaluation Engine**
  Separate 100-point scorecards for **Problem Quality**, **Solution Quality**, and **Team Feasibility**, with contradiction/staleness detection, confidence scoring, and explicit *"Do not pursue"* rejection rationales.
- **Solution Blueprint Generator & 14-Section PDF Export**
  A dedicated, checkpointed LangGraph workflow (`build_blueprint_graph`) that researches prior art, adapts the architecture and 8-phase implementation roadmap to the configured `TeamProfile`, supports per-section regeneration, and exports a 14-section PDF (`fpdf2`) with cover page, table of contents, structured tables, and page numbering.

---

## Architecture Overview

```mermaid
flowchart LR
    UI["Streamlit UI (8 Editorial Views)"] --> SVC["ResearchService"]
    SVC --> DOC["DocumentIntelligenceEngine (PDF / Groq Vision)"]
    SVC --> G1["Main Discovery & Investigation Graph (19 Nodes)"]
    SVC --> G2["Solution Blueprint Graph (4 Nodes + Approval Interrupt)"]
    G1 --> DYN["DynamicAgentFactory & InvestigationPlanner"]
    DYN --> TOOLS["ToolRegistry (Permitted Tools Only)"]
    TOOLS --> SEARCH["SearchOrchestrator (DuckDuckGo -> Conditional Tavily)"]
    TOOLS --> EXT["ContentExtractor (Tavily -> HTTPX/BS4 -> Conditional Playwright)"]
    G1 --> EVAL["Evaluation Engine (100-pt Rubrics + Evidence Confidence)"]
    G2 --> PDF["14-Section Blueprint PDF Exporter (fpdf2)"]
    SVC --> DB[("SQLite WAL: data/hacklens.db")]
    G1 --> CKPT[("LangGraph Checkpointer: data/checkpoints.db")]
    G2 --> CKPT
```

---

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| **Language** | Python 3.12+ | Core runtime |
| **Orchestration** | LangGraph + `SqliteSaver` | Parallel `Send()` fan-out, conditional replanning, interrupts, checkpointing |
| **LLM Inference** | Groq API (`langchain-groq`, `groq`) | `llama-3.3-70b-versatile` (reasoning/scoring), `llama-3.1-8b-instant` (parallel workers), `meta-llama/llama-4-scout-17b-16e-instruct` (vision OCR) |
| **Frontend** | Streamlit | 8 Linear × Editorial workspace views |
| **Validation** | Pydantic v2 + `pydantic-settings` | Structured LLM outputs, domain schemas, environment config |
| **Search** | `ddgs` (default) + `tavily-python` (conditional) | Web discovery and targeted deep-research fallback |
| **Extraction** | `pypdf`, `httpx`, `beautifulsoup4`, optional `playwright` | PDF parsing, static HTML extraction, conditional JS-SPA rendering |
| **PDF Export** | `fpdf2` | Multi-page Solution Blueprint PDF with cover, TOC, and tables |
| **Database** | SQLite (WAL mode) | Persistent runs, problems, evidence, evaluations, teams, blueprints |
| **Testing** | Pytest + `pytest-asyncio` | Mocked unit and end-to-end graph tests |

---

## Quick Start

### 1. Clone & Install Dependencies

```powershell
# Create virtual environment and install package with dev dependencies
uv venv .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
```

### 2. Configure Environment Variables

```powershell
copy .env.example .env
```

Edit `.env` with your credentials:

```env
GROQ_API_KEY=your_groq_api_key
TAVILY_API_KEY=your_tavily_api_key   # Optional: Tavily is invoked conditionally; DDG works without a key

# Optional model overrides
HACKLENS_LLM_MODEL=llama-3.3-70b-versatile
HACKLENS_FAST_MODEL=llama-3.1-8b-instant
HACKLENS_VISION_MODEL=meta-llama/llama-4-scout-17b-16e-instruct

# SQLite persistence paths
HACKLENS_DB_PATH=data/hacklens.db
HACKLENS_CHECKPOINT_DB_PATH=data/checkpoints.db
```

### 3. Launch the Application

```powershell
.venv\Scripts\streamlit.exe run app.py
```

Open the local URL shown in your terminal (default: `http://localhost:8501`).

---

## Streamlit Workspace Views

1. **Intelligence Overview** — Aggregate KPIs, provider status, and recent research run history.
2. **Discovery Studio** — Dual Manual Entry + Multi-file Upload (`PNG`, `JPG`, `WEBP`, `PDF`), OCR/Vision extraction, discrepancy resolution, HITL theme & domain verification, and run controls.
3. **Investigation Monitor** — Live graph stage, domain coverage stats, dynamically spawned agents, tool permissions, replanning events, and budget usage.
4. **Problem Explorer** — Problem details, official vs. secondary source verification, theme relevance, collected evidence with epistemic labels, 100-pt rubric breakdown, and **Generate Solution Blueprint** entry point.
5. **Solution Blueprint** — Dedicated technical planning workspace (Sections A–H), Mermaid architecture diagram, justified tech stack table, 8-phase team-adapted roadmap, per-section regeneration, and **Download Solution Blueprint (PDF)**.
6. **Solution Validator** — Submit candidate solutions or generate clearly labeled unverified AI hypotheses for comparison.
7. **Team Profile** — Configure team size, languages, frameworks, experience levels, hardware, hours, budget, APIs, and datasets.
8. **Competitive Analysis** — Ranked shortlist, side-by-side scores, rejection reasons, and Markdown/JSON report exports.

---

## Project Structure

```text
Lens/
├── app.py                          # Streamlit entrypoint & navigation
├── pyproject.toml                  # Dependencies & pytest configuration
├── .env.example                    # Environment template
├── .streamlit/config.toml          # Linear × Editorial theme tokens
├── docs/                           # Architecture, data model & roadmap specifications
│   ├── SYSTEM_ARCHITECTURE.md
│   ├── DATA_MODEL.md
│   ├── AGENT_ORCHESTRATION.md
│   ├── PRODUCT_REQUIREMENTS.md
│   ├── TECH_STACK_DECISIONS.md
│   ├── DEVELOPMENT_ROADMAP.md
│   └── TESTING_STRATEGY.md
├── src/hacklens/
│   ├── config.py                   # Settings, ExecutionBudget, competition profiles
│   ├── models/                     # Pydantic domain & rubric schemas
│   ├── persistence/                # SQLite WAL repository & LangGraph checkpointer
│   ├── llm/                        # BudgetedGroqClient with retries & token caps
│   ├── search/                     # DuckDuckGo + conditional Tavily SearchOrchestrator
│   ├── tools/                      # ToolRegistry, 3-tier ContentExtractor, source registry
│   ├── agents/                     # Theme, Document, Dynamic Planner/Factory/Runner, Blueprint
│   ├── evaluation/                 # Evidence engine, 100-pt scorers, ranker, PDF exporter
│   ├── graph/                      # Main 19-node graph & 4-node Blueprint subgraph
│   ├── services/                   # ResearchService application facade
│   └── ui/                         # Editorial CSS, components, and 8 Streamlit pages
└── tests/                          # 27 automated unit & integration tests
```

---

## Testing

Run the full test suite (all external LLM and search API calls are mocked so no API credits are consumed):

```powershell
.venv\Scripts\pytest.exe -v
```

---

## Documentation

Detailed engineering specifications live in [`docs/`](docs/):

- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Data Model & SQLite Schema](docs/DATA_MODEL.md)
- [Agent Orchestration](docs/AGENT_ORCHESTRATION.md)
- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md)
- [Technology Stack Decisions](docs/TECH_STACK_DECISIONS.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Testing Strategy](docs/TESTING_STRATEGY.md)

---

## Disclaimer

HackLens AI's 100-point Problem, Solution, and Team Feasibility rubrics are an internal decision-support framework and do not represent official Smart India Hackathon (SIH) or other competition scoring rules. AI-generated solution hypotheses are explicitly labeled as unverified proposals.

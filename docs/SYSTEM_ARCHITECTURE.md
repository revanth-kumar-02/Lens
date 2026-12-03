# HackLens AI — System Architecture

**Version:** 1.0  
**Status:** Architecture Specification & As-Built Baseline  
**Tagline:** Discover. Investigate. Validate. Compete.

---

## 1. Product Architecture Overview

HackLens AI is an autonomous hackathon intelligence, evidence-backed validation, and implementation blueprint platform built on **Python 3.12**, **LangGraph**, **LangChain**, **Groq API**, **Pydantic v2**, **SQLite**, and **Streamlit**.

Instead of a static roster of hard-coded agent personas, HackLens AI uses a **Hybrid Dynamic Orchestration** model: stable LangGraph infrastructure nodes coordinate dynamically instantiated, budget-bounded worker tasks tailored to each hackathon theme, problem statement, and evidence gap.

### Architectural Layers

| Layer | Responsibility | Key Modules |
|---|---|---|
| **Presentation Layer** | Linear × Editorial Streamlit UI, HITL review gates, PDF/Markdown/JSON exports | `app.py`, `src/hacklens/ui/` |
| **Application Service Layer** | Run lifecycle, HITL theme preview, blueprint generation, checkpoint resume | `src/hacklens/services/research_service.py` |
| **Orchestration Layer** | 19-node LangGraph `StateGraph`, `Send()` fan-out, conditional replanning | `src/hacklens/graph/` |
| **Dynamic Agent Runtime** | Theme intelligence, document intelligence, task planner, factory, worker runner | `src/hacklens/agents/` |
| **Search & Extraction Layer** | DuckDuckGo default + conditional Tavily orchestrator, BS4/HTTP sanitization | `src/hacklens/search/`, `src/hacklens/tools/` |
| **Evaluation & Blueprint Engine** | Evidence coverage/contradiction, 100-pt rubrics, team fit, PDF export | `src/hacklens/evaluation/` |
| **Persistence Layer** | SQLite WAL repository (domain data) + `SqliteSaver` (graph checkpoints) | `src/hacklens/persistence/` |

---

## 2. Parent LangGraph Topology

The orchestration graph (`build_hacklens_graph` in `src/hacklens/graph/workflow.py`) wires discovery, screening, dynamic parallel investigation, replanning, evaluation, and ranking.

```mermaid
flowchart TD
    START([START]) --> init[initialize_run]
    init --> theme[interpret_theme]
    theme --> disc_src[discover_sources]
    disc_src --> collect[collect_problem_statements]
    collect --> norm[normalize_records]
    norm --> dedup[deduplicate_records]
    dedup --> screen[screen_candidates]

    screen -->|needs_discovery_replan = true| replan_disc[replan_discovery]
    replan_disc --> collect
    screen -->|discovery complete| plan[create_investigation_plan]

    plan --> dispatch[dispatch_dynamic_tasks]
    dispatch -->|LangGraph Send fan-out| worker[execute_investigation_task]
    dispatch -->|no pending tasks| agg[aggregate_evidence]
    worker --> agg

    agg --> eval_ev[evaluate_evidence]
    eval_ev -->|needs_replan = true| replan_inv[replan_investigation]
    replan_inv --> dispatch
    eval_ev -->|evidence sufficient or budget cap| score[score_problem]

    score --> val_sol[validate_solution]
    val_sol --> team[assess_team_feasibility]
    team --> rank[rank_candidates]
    rank --> report[generate_final_report]
    report --> END([END])
```

### Deterministic vs. LLM Operations

- **Deterministic Python (No LLM):** URL canonicalization, source domain provenance (`classify_source_provenance`), SHA-1 deduplication (`_normalize_dedup_key`), rubric arithmetic (`classify_recommendation`), evidence staleness/contradiction heuristics, SQLite CRUD, budget enforcement, and PDF rendering.
- **LLM Reasoning (Groq):** Theme semantic interpretation, dynamic domain discovery, task-specific investigation planning, evidence claim synthesis from sanitized excerpts, rubric scoring rationale, AI solution hypothesis generation, and Solution Blueprint synthesis.

---

## 3. Subgraph Boundaries & Approval Checkpoints

| Workflow Boundary | Current Implementation | Target Subgraph / Checkpoint |
|---|---|---|
| **Theme & Document Intelligence** | `DocumentIntelligenceEngine` + `ThemeIntelligenceEngine` + `interpret_theme` node | **Checkpoint 1 & 2 (HITL):** User reviews extracted fields, resolves discrepancies, edits domains, and clicks **Confirm and Continue** before discovery starts. |
| **Dynamic Discovery** | `discover_sources` → `collect_problem_statements` → `normalize_records` → `deduplicate_records` → `screen_candidates` ↔ `replan_discovery` | Concurrent DuckDuckGo default + conditional Tavily fallback; rejects off-theme items. |
| **Dynamic Investigation** | `create_investigation_plan` → `dispatch_dynamic_tasks` → `Send(execute_investigation_task)` → `aggregate_evidence` → `evaluate_evidence` ↔ `replan_investigation` | Parallel worker fan-out with strict `permitted_tools` and `ExecutionBudget`. |
| **Evaluation & Ranking** | `score_problem` → `validate_solution` → `assess_team_feasibility` → `rank_candidates` → `generate_final_report` | **Checkpoint 3 & 4:** Ranked shortlist in Problem Explorer / Competitive Analysis + Solution Validator comparison. |
| **Solution Blueprint** | `build_blueprint_graph()` (`blueprint_graph.py`) + `BlueprintGenerator` + `export_blueprint_pdf` (`fpdf2`) | **Checkpoint 5:** Dedicated checkpointed LangGraph workflow with `interrupt_before=["approve_blueprint"]`, per-section regeneration, and 14-section PDF export. |

---

## 4. Streamlit View Consolidation (8 Views)

All 12 logical product screens are consolidated into 8 ergonomic Streamlit views in `app.py`:

| Logical Screen | Actual Streamlit View (`src/hacklens/ui/pages/`) |
|---|---|
| Dashboard & Research History | `Intelligence Overview` (`dashboard.py`) |
| Discovery Studio & Theme Interpretation Review | `Discovery Studio` (`discovery_studio.py`) |
| Investigation Monitor | `Investigation Monitor` (`investigation_monitor.py`) |
| Problem Explorer & Problem Details | `Problem Explorer` (`problem_explorer.py`) |
| Solution Blueprint Workspace & Document Export | `Solution Blueprint` (`solution_blueprint.py`) |
| Solution Validator | `Solution Validator` (`solution_validator.py`) |
| Team Profile | `Team Profile` (`team_profile.py`) |
| Competitive Analysis & Report Export | `Competitive Analysis` (`competitive_analysis.py`) |

---

## 4. Storage Architecture

1. **Domain Database (`data/hacklens.db`, SQLite WAL):** Stores `research_runs`, `theme_plans` (including `original_ai_json` for HITL auditability), `document_extractions`, `problem_statements`, `agent_tasks`, `evidence`, `replan_events`, `team_profiles`, `solution_proposals`, `evaluations`, and `solution_blueprints`.
2. **Checkpoint Database (`data/checkpoints.db`, LangGraph `SqliteSaver`):** Isolated from domain tables so execution state recovery (`thread_id = run_id`) does not couple to business queries.
3. **PostgreSQL Migration Path:** `HackLensRepository` encapsulates all SQL behind typed Pydantic methods, allowing drop-in replacement with `psycopg` / SQLAlchemy without modifying graph nodes or services.

---

## 5. Security, Reliability & Trade-offs

- **Untrusted Input Isolation:** `sanitize_untrusted_text()` strips control characters, `<script>`/`<style>`/`<iframe>` tags, and neutralizes indirect prompt-injection patterns before any retrieved text reaches Groq.
- **Strict Tool Whitelisting:** `ToolRegistry.execute()` raises `ToolPermissionError` if a worker attempts to call any tool outside its runtime-assigned `permitted_tools`.
- **Execution Budgets:** `ExecutionBudget` caps `max_agent_instances`, `max_concurrent_tasks`, `max_replan_cycles`, `max_llm_calls`, `token_budget`, `search_budget`, and `wall_clock_timeout_sec`.
- **Resolved Architectural Decisions:**
  - *PDF Engine (`fpdf2`):* Retained pure-Python `fpdf2` (`blueprint_pdf.py`), which satisfies cover page, table of contents, structured tables (`pdf.table()`), Mermaid diagram block, and `Page X of Y` numbering without ReportLab C-dependencies.
  - *Conditional Web Extraction (`extract.py`):* Uses a 3-tier strategy: Tavily Extract → `httpx` + `BeautifulSoup` → conditional `Playwright` invoked only when a JS-rendered SPA shell is detected.

# HackLens V2 — Frontend Migration Plan

> **Phase 1 deliverable**: Complete repository audit and architecture plan for migrating HackLens AI from Streamlit to a mobile-first React Progressive Web Application (PWA).

---

## 1. Existing Frontend Architecture (Streamlit)

- **Entry point**: `app.py` (conversation-first Streamlit shell, 145 lines).
- **State management**: `st.session_state` (`active_conversation_id`, `active_run_id`, `nav_page`) backed by `HackLensRepository` SQLite persistence.
- **Navigation model**:
  - **State A (Initial)**: Sidebar shows branding, `+ New Conversation`, and recent conversations list. Main area renders `Research Chat` only.
  - **State B (Active workspace)**: Once `conv.run_id` or `active_run_id` is present, sidebar reveals a 9-page radio navigation menu.
- **Styling**: `src/hacklens/ui/styles.py` (light editorial serif theme with Crimson Pro / Source Code Pro) and `src/hacklens/ui/components.py`.
- **Pages** (`src/hacklens/ui/pages/`):
  1. `chat_assistant.py` — Conversational intake, file upload (poster/PDF/image OCR), theme resolution, live streaming execution via `service.stream_research_run(..., on_stage_update=...)`, and grounded follow-up Q&A.
  2. `dashboard.py` — Intelligence overview with aggregated run/problem/evidence KPIs.
  3. `discovery_studio.py` — Discovery results view with confidence badges and separated collections.
  4. `investigation_monitor.py` — Live/historical view of dynamic agent tasks, replan events, and execution metrics.
  5. `problem_explorer.py` — Filterable/sortable explorer for discovered `ProblemStatement` records and evidence.
  6. `solution_validator.py` — User solution proposal input and validation against problem criteria.
  7. `solution_blueprint.py` — Dedicated LangGraph-generated solution blueprint viewer and single-section regeneration.
  8. `team_profile.py` — Team skills/constraints profile editor used for feasibility scoring.
  9. `competitive_analysis.py` — Side-by-side competitive readiness comparison.
- **Legacy assets**: `designs/stitch/*.html` (7 static HTML design references), `.streamlit/config.toml`.

---

## 2. Existing Backend Architecture (Python)

> **Important audit finding**: There is **no FastAPI server in the repository yet**. The frontend currently calls `ResearchService` directly inside the Streamlit Python process. A thin, additive FastAPI layer (`src/hacklens/api/`) is required to expose the existing backend to React over REST and SSE without modifying working core logic.

- **Package root**: `src/hacklens/` (Python >=3.11, `pyproject.toml` with Hatchling).
- **Orchestration service**: `src/hacklens/services/research_service.py` (`ResearchService`):
  - `ensure_default_team()`
  - `analyze_uploaded_materials(files, manual_name, manual_theme)` — OCR (`rapidocr-onnxruntime`), PDF (`pypdf`), and optional Groq vision extraction.
  - `resolve_theme_from_message(...)` — Conversational intent and ordinal theme selection.
  - `generate_theme_plan(...)` — FR-00 `ThemeDiscoveryPlan` generator.
  - `start_research_run(...)` — Synchronous LangGraph invoke with SQLite checkpointer.
  - `stream_research_run(..., on_stage_update=...)` — Real-time `graph.stream(..., stream_mode="updates")`.
  - `resume_run(run_id)` — Resume from SQLite checkpoint (`data/checkpoints.db`).
  - `answer_research_question(run_id, question)` — Grounded Q&A over persisted problems/evidence.
  - `generate_solution_blueprint(problem_id, team_id)` / `regenerate_blueprint_section(...)`.
- **LangGraph workflow** (`src/hacklens/graph/workflow.py` + `state.py` + `nodes.py`):
  - 17-node `StateGraph(HackLensState)` with `Send()` parallel fan-out for `execute_investigation_task`.
  - Discovery loop: `initialize_run` → `interpret_theme` → `discover_sources` → `collect_problem_statements` → `normalize_records` → `deduplicate_records` → `screen_candidates` (conditional `replan_discovery` loop).
  - Investigation loop: `create_investigation_plan` → `dispatch_dynamic_tasks` → `execute_investigation_task` (parallel) → `aggregate_evidence` → `evaluate_evidence` (conditional `replan_investigation` loop).
  - Evaluation pipeline: `score_problem` → `validate_solution` → `assess_team_feasibility` → `rank_candidates` → `generate_final_report` → `END`.
  - Separate `blueprint_graph.py` for solution blueprint generation.
- **Persistence** (`src/hacklens/persistence/database.py` + `checkpointer.py`):
  - SQLite (`data/hacklens.db`) via `HackLensRepository` with full CRUD for runs, theme plans, document extractions, blueprints, conversations, problems, discovery records (`CompetitionProblemStatement`, `RealWorldProblemOpportunity`, `SupportingResearchEvidence`), agent tasks, evidence, replan events, team profiles, solution proposals, and evaluations.
  - LangGraph checkpoints (`data/checkpoints.db`).
- **Search & LLM**:
  - `src/hacklens/search/`: `TavilyProvider`, `DuckDuckGoProvider`, `SearchOrchestrator`, `CircuitBreaker`.
  - `src/hacklens/llm/groq_client.py`: `BudgetedGroqClient` with `HACKLENS_LLM_MODEL` (`openai/gpt-oss-120b`) and `HACKLENS_FAST_MODEL` (`openai/gpt-oss-20b`).
- **Authentication**: None currently implemented (single-user local/self-hosted app).

---

## 3. Streamlit Feature Inventory

| Feature | Current Streamlit Module | Backend Dependency |
|---|---|---|
| New / recent conversations | `app.py` | `repo.save_conversation`, `repo.list_conversations`, `repo.get_conversation` |
| Conversational research intake | `chat_assistant.py` | `resolve_theme_from_message`, `generate_theme_plan` |
| File upload (PDF/image/poster) | `chat_assistant.py` | `analyze_uploaded_materials` |
| Live research execution | `chat_assistant.py` + `investigation_monitor.py` | `stream_research_run`, `repo.list_agent_tasks`, `repo.list_replan_events` |
| Grounded follow-up Q&A | `chat_assistant.py` | `answer_research_question` |
| Intelligence overview KPIs | `dashboard.py` | `repo.get_dashboard_stats`, `repo.list_runs` |
| Discovery results | `discovery_studio.py` | `repo.list_discovery_records`, `repo.list_competition_problem_statements`, `repo.list_real_world_opportunities`, `repo.list_supporting_research_evidence` |
| Problem explorer | `problem_explorer.py` | `repo.list_problems`, `repo.get_problem`, `repo.list_evidence` |
| Solution validator | `solution_validator.py` | `repo.save_solution_proposal`, `repo.list_solutions` |
| Solution blueprint & PDF export | `solution_blueprint.py` | `generate_solution_blueprint`, `regenerate_blueprint_section`, `blueprint_pdf.py` |
| Team profile editor | `team_profile.py` | `ensure_default_team`, `repo.save_team_profile`, `repo.list_team_profiles` |
| Competitive analysis | `competitive_analysis.py` | `repo.list_evaluations`, `repo.list_problems` |

---

## 4. Feature-to-React Migration Mapping

| HackLens V2 Screen / Route | Migrated Streamlit Features | Primary Components |
|---|---|---|
| `/` — **AI Assistant (Home)** | `chat_assistant.py`, recent conversations drawer | Brand header, model selector (from `/api/config`), "How can I help?", prompt chips, chat input with attachment upload + Deep Research toggle + send |
| `/runs/:runId/execution` — **Research Execution** | `chat_assistant.py` live stage updates + `investigation_monitor.py` | Request header, status badge (`running`/`completed`/`failed`/`cancelled`/`interrupted`), live SSE agent timeline, completed/active/pending task lists, progress bar, discovered sources, artifact CTA |
| `/runs/:runId/results` — **Research Results / Artifact Viewer** | `discovery_studio.py`, `problem_explorer.py`, `competitive_analysis.py`, `solution_blueprint.py`, `dashboard.py` | Markdown report renderer, problem statement cards with relevance scores & domain chips, source URLs & evidence snippets, Recharts score comparison, blueprint viewer, export/share actions |
| `/history` — **Research History** | Sidebar recent conversations + `dashboard.py` run list | Searchable run & conversation history with status badges and quick resume |
| `/saved` — **Saved Discoveries** | Cross-run problem explorer bookmarks | Client-persisted or DB-backed saved problem statements with filter & quick open |
| `/settings` — **Settings** | `team_profile.py` + runtime model/API status | Team profile form (React Hook Form + Zod), active model/provider status (read-only from `/api/config`), PWA install prompt |

---

## 5. API Integration Requirements (New Thin FastAPI Layer)

Add `src/hacklens/api/` (`app.py`, `schemas.py`) without altering existing `ResearchService`, LangGraph, or SQLite logic:

### REST Endpoints
- `GET /api/health` — Backend liveness + DB/provider readiness.
- `GET /api/config` — Available models (`hacklens_llm_model`, `hacklens_fast_model`), `has_groq`, `has_tavily`, competition profiles.
- `GET /api/stats` — Dashboard stats from `repo.get_dashboard_stats()`.
- `GET /api/conversations` / `POST /api/conversations` / `GET /api/conversations/{id}` — Conversation CRUD.
- `POST /api/conversations/{id}/messages` — Send message, optionally trigger grounded Q&A or return next research action.
- `POST /api/uploads/analyze` — Multipart upload wired to `service.analyze_uploaded_materials(...)`.
- `GET /api/runs` / `POST /api/runs` / `GET /api/runs/{run_id}` — List, create (starts background thread running `stream_research_run`), and fetch run + metrics.
- `POST /api/runs/{run_id}/resume` — Resume interrupted run via `service.resume_run(run_id)`.
- `POST /api/runs/{run_id}/cancel` — Cooperative cancellation flag for active background run.
- `GET /api/runs/{run_id}/problems` — Discovered problem statements & separated collections.
- `GET /api/runs/{run_id}/evidence` — Evidence items for a run (optional `problem_id` filter).
- `GET /api/runs/{run_id}/tasks` — Agent tasks & replan events.
- `GET /api/runs/{run_id}/evaluations` — Evaluation scores & competitive readiness.
- `GET /api/problems/{problem_id}` — Single problem + evidence + blueprint if present.
- `POST /api/problems/{problem_id}/blueprint` — Trigger `service.generate_solution_blueprint(...)`.
- `GET /api/team` / `PUT /api/team` — Default team profile read/update.

### SSE Endpoint
- `GET /api/runs/{run_id}/events` — `text/event-stream` streaming real LangGraph node transitions (`stage_update`), task status changes, discovered counts, and terminal events (`completed`, `failed`, `cancelled`, `interrupted`), with replay of last known state on reconnect.

---

## 6. Proposed Frontend Folder Structure (`frontend/`)

```text
frontend/
  index.html
  vite.config.ts
  tsconfig.json
  package.json
  public/
    manifest.webmanifest
    icons/
    offline.html
  src/
    main.tsx
    app/
      App.tsx
      router/
        index.tsx
      providers/
        QueryProvider.tsx
    components/
      ui/          # shadcn/ui primitives (button, card, badge, input, dialog, sheet, tabs, progress)
      shared/      # AppShell, BottomNav, SidebarNav, StatusBadge, SourceLink, EmptyState, ErrorState
    features/
      assistant/   # Home AI Assistant screen, prompt chips, composer, upload preview, model selector
      execution/   # Live SSE Research Execution timeline, task lists, discovered sources
      artifacts/   # Research report viewer, problem cards, Recharts charts, evidence drawer, export
      history/     # Research run & conversation history list
      saved/       # Saved discoveries (bookmarked problem statements)
      settings/    # Team profile editor (RHF + Zod), backend status, PWA install
    hooks/
      useRunEvents.ts
      useSavedDiscoveries.ts
      usePwaInstall.ts
    services/
      api/
        client.ts
        endpoints.ts
      events/
        sseClient.ts
    types/
      api.ts
    utils/
      cn.ts
      format.ts
    styles/
      globals.css
```

---

## 7. Migration Risks and Dependencies

| Risk | Mitigation |
|---|---|
| No existing HTTP/SSE server | Add minimal `src/hacklens/api/` with FastAPI + `uvicorn` as optional/added dependencies; keep `app.py` (Streamlit) untouched and independently runnable. |
| Long-running LangGraph runs blocking HTTP | Execute `stream_research_run` in a background thread per `run_id`, publishing events to an in-memory fan-out queue + SQLite persistence so reconnecting clients restore state. |
| Missing `fastapi` / `uvicorn` / `python-multipart` | Add to `pyproject.toml` and install into `.venv` before starting backend API. |
| Mobile viewport & keyboard overflow | Use `100dvh`, `env(safe-area-inset-*)`, sticky mobile composer, and test at 360px, 390px, 430px, 768px, 1440px. |
| Private data cached by PWA service worker | Network-only / bypass strategy for `/api/*` and SSE streams; cache only static app shell assets. |
| Premature Streamlit removal | Keep `app.py` and `src/hacklens/ui/` intact until React PWA is verified end-to-end. |

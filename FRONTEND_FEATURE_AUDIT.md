# HackLens V2 — Frontend Feature Audit

> **Phase 1 deliverable**: Verified inventory of the React frontend, FastAPI bridge, LangGraph orchestration, SQLite persistence, and missing integrations prior to wiring real functionality.

---

## 1. Existing Features & Working Components

### Frontend (`frontend/src/`)
| Component / File | Status | Notes |
|---|---|---|
| `app/App.tsx` | Working | Routes `/`, `/runs/:runId/execution`, `/runs/:runId/results` |
| `components/shared/AppHeader.tsx` | Visual only | `onHistoryClick` / `onProfileClick` route to demo pages |
| `components/shared/ModelSelector.tsx` | Interactive (mock) | Dropdown works, currently reads `MODEL_OPTIONS` fixture |
| `components/shared/ChatComposer.tsx` | Interactive (partial) | Enter/submit, Deep Research toggle work; attach & mic are stubs |
| `features/assistant/WelcomeScreen.tsx` | Visual + animated | Horizon glow, motion entrance, navigates to `/runs/demo/execution` |
| `features/assistant/SuggestedPrompt.tsx` | Interactive (mock) | Submits static fixture prompt |
| `features/execution/ExecutionScreen.tsx` | Visual (mock) | Uses `mockData.ts` instead of `GET /api/runs/:runId` + SSE |
| `features/execution/AgentActivity.tsx` | Visual (mock) | Renders static chips |
| `features/execution/TaskProgress.tsx` | Interactive (mock) | Expands/collapses static task rows |
| `features/execution/ArtifactCard.tsx` | Interactive (mock) | Navigates to `/runs/demo/results` |
| `features/artifacts/ResearchViewer.tsx` | Visual (mock) | Static stock-market report & Recharts charts |
| `services/api/client.ts` | Ready | Typed fetch wrapper (not yet wrapped in TanStack Query) |
| `services/events/sseClient.ts` | Ready (basic) | `EventSource` wrapper (needs auto-reconnect + backoff) |

### Backend (`src/hacklens/api/app.py`) — Verified Live
Running at `http://127.0.0.1:8000` (`has_groq: true`, `has_tavily: true`).

---

## 2. Available vs Missing API Endpoints

### Currently Implemented
- `GET /api/health` — `{ status, has_groq, has_tavily }`
- `GET /api/config` — Real models (`hacklens_llm_model`, `hacklens_fast_model`), provider flags, `competition_profiles`
- `GET /api/runs` — List runs + metrics from SQLite
- `POST /api/runs` — Starts background `stream_research_run` (**bug found**: `create_run` saves one `run_id`, then `stream_research_run` creates a second `run_id` — must be fixed so SSE & `GET /api/runs/{run_id}` match)
- `GET /api/runs/{run_id}` — Returns `run`, `metrics`, `problems`, `tasks`, `evidence`, `evaluations`
- `POST /api/runs/{run_id}/ask` — Grounded follow-up Q&A via `answer_research_question`
- `GET /api/runs/{run_id}/events` — SSE stream (`connected`, `status`, `stage_update`, `done`, `error`)

### Missing Endpoints Needed for Phases 3–8
- `GET /api/conversations`, `POST /api/conversations`, `GET /api/conversations/{id}`, `POST /api/conversations/{id}/messages`
- `POST /api/runs/{run_id}/cancel` (cooperative cancellation) & `POST /api/runs/{run_id}/resume` (SQLite checkpoint resume)
- `POST /api/uploads/analyze` (multipart OCR/PDF extraction via `DocumentIntelligenceEngine`)
- `GET /api/problems/{problem_id}`, `POST /api/problems/{problem_id}/blueprint`
- `GET /api/team` & `PUT /api/team` (default team profile editor for Settings)
- `GET /api/stats` (dashboard counters from `repo.get_dashboard_stats()`)
- Replay of last known run stage on SSE reconnect

---

## 3. Implementation Sequence

1. **Phase 2 (Current)**: Install TanStack Query, create `QueryProvider`, upgrade `api/client.ts` (typed error class, abort signal support, retry policy), upgrade `sseClient.ts` (exponential backoff reconnect + status tracking), and fix the `run_id` mismatch bug in `src/hacklens/api/app.py`.
2. **Phase 3 (AI Assistant)**: Wire `WelcomeScreen` to `GET /api/config`, real conversation creation, and explicit Deep Research launch (`POST /api/runs`).
3. **Phase 4 (Deep Research Execution)**: Wire `ExecutionScreen` to `GET /api/runs/:runId` + live SSE updates, real `AgentTask` rows, and grounded follow-up Q&A (`POST /api/runs/:runId/ask`).
4. **Phase 5 (Research Results)**: Wire `ResearchViewer` to real `ProblemStatement`, `Evidence`, and `Evaluation` records with Recharts score comparison.
5. **Phase 6 (Research History)**: Add `/history` view backed by `GET /api/runs` & conversations.
6. **Phase 7 (Saved Discoveries)**: Add `/saved` bookmarks view.
7. **Phase 8 (Settings)**: Add `/settings` backed by `GET /api/config` & `GET/PUT /api/team`.
8. **Phase 9 (PWA)**: Complete icons, service worker, offline fallback, safe network-only `/api/*` policy.

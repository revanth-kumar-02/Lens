# HackLens AI — Real-User E2E Test Report (Chrome Debugging)

## 1. Testing Environment

- **Frontend:** `http://127.0.0.1:5173/` (React 19 + Vite 6 + TypeScript + Tailwind CSS v4)
- **Backend:** `http://127.0.0.1:8000` (FastAPI + LangGraph + SQLite + OpenRouter + Groq + Tavily)
- **Health check:** `GET /api/health` → `{"status":"ok","has_openrouter":true,"has_groq":true,"has_tavily":true}`
- **Browser:** Live Chrome session via DevTools/browser automation (no source code modified during QA)

---

## 2. Scenario Results Summary

| Scenario | Status | Summary |
|---|---|---|
| A — First-Time User Experience (`/`) | **PARTIAL** | Layout, model selector, History/Profile nav, Deep Research toggle, empty/whitespace guard all **PASS**. Attach (`+`) and Microphone buttons are **inert (FAIL)**. |
| B — Normal AI Assistant (Deep Research OFF) | **FAIL (P1)** | Toggling `Deep research` OFF still calls `POST /api/runs` and launches a full Deep Research run instead of a normal chat response. |
| C — Deep Research Lifecycle | **PASS** | `run_79a8b21888c5` progressed through real LangGraph + OpenRouter + Tavily execution to **21 problems · 60 evidence items · `score_problem`**. |
| D — Discovery Quality (older run `run_79a8b21888c5`) | **FAIL (P1 on persisted pre-fix data)** | Older pre-pipeline run contains duplicate `"451"`, `"Skip to content CONTACT"`, `"404 Not Found"`, winners table, PPT template, and raw PDF URL title. *(New `discovery_quality.py` pipeline passed 8/8 unit tests + caught all 6 noisy items on the 21-result regression audit; restart FastAPI and run fresh search to confirm in live DB.)* |
| F — Navigation & Persistence | **PASS** | `/history` loads real runs, reopening `run_79a8b21888c5` restores live state, browser reload keeps state intact, `/saved` and `/settings` match real counts (`8 runs · 99 problems · 49 evaluated · 1 shortlisted`). |
| G — Error Handling | **PARTIAL** | `/runs/nonexistent-id-qa/execution` renders a friendly error message on `404`. However, `GET /api/runs/nonexistent-id-qa/events` returns `200` (opens empty SSE stream for nonexistent run) and follow-up composer remains enabled. |
| H — Responsive & Mobile PWA | **PASS (with notes)** | Zero horizontal overflow or clipping at `360×800`, `390×844`, `768×1024`, and `1680×900`. Manifest loads cleanly (`standalone`). Service worker intentionally registers only in production builds (`import.meta.env.PROD`). |

---

## 3. Verified Live Evidence

- **Console:** Zero JS runtime errors across all tested screens. Minor DevTools notices: missing `id`/`name` on composer `<textarea>`, React StrictMode dev-only double-mount abort on initial GETs.
- **Network:** `/api/config`, `/api/runs`, `/api/stats`, `/api/team`, `/api/runs/run_79a8b21888c5`, and SSE `/events` all returned `200 OK`. Nonexistent run returned `404` on GET, `200` on SSE.
- **API Integration:** Real OpenRouter free catalog (`9` live models, zero Gemma) loaded cleanly and persisted runs/stats accurately.
- **Mobile Responsiveness:**
  - `360×800`: `scrollWidth=360 / innerWidth=360` (PASS)
  - `390×844`: `scrollWidth=390 / innerWidth=390` (PASS)
  - `768×1024`: `scrollWidth=768 / innerWidth=768` (PASS)
  - `1680×900`: `scrollWidth=1680 / innerWidth=1680` (PASS)

---

## 4. Overall Release Readiness

**Conditional Go (Beta / Internal Testing).** Core Deep Research, live SSE execution, history persistence, saved discoveries, settings, and multi-model OpenRouter integration work end-to-end with zero crashes and clean mobile/desktop responsiveness. Before public release, resolve the **P1** items in [HACKLENS_BUG_BACKLOG.md](file:///d:/MySpace/Projects/Unfinished/Lens/HACKLENS_BUG_BACKLOG.md) (separate normal chat mode from Deep Research, wire or hide Attach/Mic buttons, and return `404` on SSE for nonexistent run IDs).

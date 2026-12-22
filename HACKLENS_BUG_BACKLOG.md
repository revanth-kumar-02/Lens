# HackLens AI — Bug Backlog (Prioritized from Chrome E2E QA)

> No P0 (critical crash / data loss / security) bugs were found during live Chrome QA.

---

## P0 — Critical
*None discovered.*

---

## P1 — High

### BUG-001: Deep Research OFF still starts a full Deep Research run
- **Feature:** Home / AI Assistant (`/`)
- **Repro:** Toggle `Deep research` OFF → type `"What is Smart India Hackathon?"` → click Send.
- **Expected:** Starts a lightweight normal chat conversation and answers directly.
- **Actual:** Calls `POST /api/runs` with `deep_research: false` and navigates to `/runs/:runId/execution` running the full discovery pipeline.
- **Suggested Fix:** Add a lightweight `POST /api/chat` endpoint for direct LLM replies when `deep_research === false`, keeping `POST /api/runs` strictly for Deep Research mode.

### BUG-002: Persisted pre-pipeline run (`run_79a8b21888c5`) contains noisy/duplicate entries
- **Feature:** Discovery Quality / Results (`/runs/:runId/results`)
- **Repro:** Open `/runs/run_79a8b21888c5/results`.
- **Expected:** Only clean problem statements; no duplicate `"451"`, `"Skip to content"`, winners table, or team PPT template.
- **Actual:** Old run persisted before `discovery_quality.py` was wired still displays 21 unfiltered items.
- **Suggested Fix:** Restart FastAPI so the updated `nodes.py` + `discovery_quality.py` runs on all new searches; optionally run a one-time cleanup script on historical rows.

---

## P2 — Medium

### BUG-003: Attach file (`+`) button is inert
- **Feature:** Chat Composer (`ChatComposer.tsx`)
- **Repro:** Click `+` (`Attach file`) button on `/`.
- **Expected:** Opens a file picker wired to `POST /api/uploads/analyze`.
- **Actual:** Nothing happens (`0` `input[type="file"]` elements in DOM).
- **Suggested Fix:** Wire a hidden `<input type="file" accept=".pdf,.png,.jpg,.jpeg" />` to `POST /api/uploads/analyze` and show uploaded filename chip.

### BUG-004: Voice input (Microphone) button is inert
- **Feature:** Chat Composer (`ChatComposer.tsx`)
- **Repro:** Click Microphone icon on `/`.
- **Expected:** Starts Web Speech API dictation or is hidden when unsupported.
- **Actual:** Nothing happens.
- **Suggested Fix:** Wire `SpeechRecognition` / `webkitSpeechRecognition` or hide the button when unsupported/disabled.

### BUG-005: `GET /api/runs/{bad_id}/events` returns `200` for nonexistent runs
- **Feature:** SSE endpoint (`src/hacklens/api/app.py`)
- **Repro:** Open `/runs/nonexistent-id-qa/execution`.
- **Expected:** `GET /api/runs/nonexistent-id-qa/events` returns `404` and follow-up composer is hidden/disabled.
- **Actual:** SSE returns `200` (stays open) and follow-up composer remains enabled on error state.
- **Suggested Fix:** Verify `svc.repo.get_run(run_id)` before opening `StreamingResponse` (return `404` if missing), and hide/disable `ChatComposer` when `runQuery.isError`.

---

## P3 — Low

### BUG-006: Composer `<textarea>` missing `id` and `name`
- **Feature:** Accessibility / DevTools issue on `/`
- **Suggested Fix:** Add `id="hacklens-prompt-input"` and `name="prompt"` to `<textarea>` in `ChatComposer.tsx`.

### BUG-007: Send button stays visually enabled on empty input
- **Feature:** UX polish (`ChatComposer.tsx`)
- **Suggested Fix:** Set `disabled={!value.trim()}` with subtle muted opacity when empty.

### BUG-008: Model selector listbox & History search accessibility
- **Feature:** Accessibility (`ModelSelector.tsx`, `HistoryScreen.tsx`)
- **Suggested Fix:** Put `role="option"` + `aria-selected` on the clickable element itself inside `ModelSelector`, and add `aria-label="Search runs"` on the `/history` input.

### BUG-009: Manifest lacks dedicated `192x192` and `512x512` PNG icons
- **Feature:** PWA installability (`manifest.webmanifest`)
- **Suggested Fix:** Generate resized `192×192` and `512×512` PNG variants from `hacklens.png`.

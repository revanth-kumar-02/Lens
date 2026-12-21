"""FastAPI REST & SSE server wrapping HackLens ResearchService without altering core logic."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from hacklens.config import DEFAULT_COMPETITION_PROFILES
from hacklens.models.domain import ResearchRun, ResearchStatus
from hacklens.services.research_service import ResearchService

app = FastAPI(title="HackLens AI API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_service: ResearchService | None = None
_run_queues: dict[str, list[queue.Queue[dict[str, Any]]]] = {}
_run_lock = threading.Lock()


def get_service() -> ResearchService:
    global _service
    if _service is None:
        _service = ResearchService()
    return _service


def _publish_event(run_id: str, event: dict[str, Any]) -> None:
    with _run_lock:
        subscribers = list(_run_queues.get(run_id, []))
    for q in subscribers:
        try:
            q.put_nowait(event)
        except queue.Full:
            pass


class CreateRunRequest(BaseModel):
    query: str = Field(..., min_length=1)
    hackathon_theme: str = ""
    competition_profile: str = "general_india"
    requested_batch_size: int = Field(default=20, ge=1, le=50)
    deep_research: bool = True


class FollowUpRequest(BaseModel):
    question: str = Field(..., min_length=1)


@app.get("/api/health")
def health() -> dict[str, Any]:
    svc = get_service()
    return {
        "status": "ok",
        "has_groq": svc.settings.has_groq,
        "has_tavily": svc.settings.has_tavily,
    }


@app.get("/api/config")
def get_config() -> dict[str, Any]:
    svc = get_service()
    return {
        "models": [
            {"id": svc.settings.hacklens_llm_model, "label": svc.settings.hacklens_llm_model.split("/")[-1]},
            {"id": svc.settings.hacklens_fast_model, "label": svc.settings.hacklens_fast_model.split("/")[-1]},
        ],
        "has_groq": svc.settings.has_groq,
        "has_tavily": svc.settings.has_tavily,
        "competition_profiles": [
            {"id": p.profile_id, "name": p.name, "description": p.description}
            for p in DEFAULT_COMPETITION_PROFILES.values()
        ],
    }


@app.get("/api/runs")
def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    svc = get_service()
    rows = svc.repo.list_runs(limit=limit)
    return [
        {
            "run": run.model_dump(mode="json"),
            "metrics": metrics.model_dump(mode="json") if metrics else None,
        }
        for run, metrics in rows
    ]


@app.post("/api/runs")
def create_run(payload: CreateRunRequest) -> dict[str, Any]:
    svc = get_service()
    svc.ensure_default_team()
    effective_theme = payload.hackathon_theme.strip() or payload.query.strip()
    run = ResearchRun(
        query=payload.query.strip(),
        hackathon_theme=effective_theme,
        competition_profile=payload.competition_profile,
        requested_batch_size=payload.requested_batch_size,
    )
    svc.repo.save_run(run)

    def _worker() -> None:
        _publish_event(run.run_id, {"type": "status", "status": "running", "stage": "initialize_run"})
        try:
            def _on_stage(node_name: str, node_out: dict[str, Any]) -> None:
                _publish_event(
                    run.run_id,
                    {
                        "type": "stage_update",
                        "stage": node_name,
                        "keys": list(node_out.keys()) if isinstance(node_out, dict) else [],
                    },
                )

            completed = svc.stream_research_run(
                query=run.query,
                hackathon_theme=effective_theme,
                competition_profile=payload.competition_profile,
                requested_batch_size=payload.requested_batch_size,
                generate_hypotheses=payload.deep_research,
                on_stage_update=_on_stage,
            )
            _publish_event(
                run.run_id,
                {"type": "done", "status": completed.status.value, "run_id": completed.run_id},
            )
        except Exception as exc:
            svc.repo.update_run_status(
                run.run_id,
                ResearchStatus.FAILED,
                "error",
                error_message=str(exc),
            )
            _publish_event(run.run_id, {"type": "error", "message": str(exc)})

    threading.Thread(target=_worker, daemon=True).start()
    return {"run_id": run.run_id, "status": run.status.value, "query": run.query}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    svc = get_service()
    found = svc.repo.get_run(run_id)
    if not found:
        raise HTTPException(status_code=404, detail="Run not found")
    run, metrics = found
    problems = svc.repo.list_problems(run_id)
    tasks = svc.repo.list_agent_tasks(run_id)
    evidence = svc.repo.list_evidence(run_id=run_id)
    evaluations = svc.repo.list_evaluations(run_id)
    return {
        "run": run.model_dump(mode="json"),
        "metrics": metrics.model_dump(mode="json") if metrics else None,
        "problems": [p.model_dump(mode="json") for p in problems],
        "tasks": [t.model_dump(mode="json") for t in tasks],
        "evidence": [e.model_dump(mode="json") for e in evidence],
        "evaluations": [ev.model_dump(mode="json") for ev in evaluations],
    }


@app.post("/api/runs/{run_id}/ask")
def ask_follow_up(run_id: str, payload: FollowUpRequest) -> dict[str, Any]:
    svc = get_service()
    found = svc.repo.get_run(run_id)
    if not found:
        raise HTTPException(status_code=404, detail="Run not found")
    answer = svc.answer_research_question(run_id, payload.question)
    return {"run_id": run_id, "answer": answer}


@app.get("/api/runs/{run_id}/events")
async def stream_events(run_id: str) -> StreamingResponse:
    q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=200)
    with _run_lock:
        _run_queues.setdefault(run_id, []).append(q)

    async def _event_gen():
        try:
            yield f"data: {json.dumps({'type': 'connected', 'run_id': run_id})}\n\n"
            while True:
                try:
                    ev = q.get_nowait()
                    yield f"data: {json.dumps(ev)}\n\n"
                    if ev.get("type") in ("done", "error"):
                        break
                except queue.Empty:
                    yield ": keep-alive\n\n"
                    await asyncio.sleep(1.0)
        finally:
            with _run_lock:
                subs = _run_queues.get(run_id, [])
                if q in subs:
                    subs.remove(q)

    return StreamingResponse(_event_gen(), media_type="text/event-stream")

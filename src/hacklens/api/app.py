"""FastAPI REST & SSE server wrapping HackLens ResearchService without altering core logic."""

from __future__ import annotations

import asyncio
import json
import queue
import threading
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from hacklens.agents.document_intelligence import UploadedFilePayload
from hacklens.config import DEFAULT_COMPETITION_PROFILES, ExecutionBudget
from hacklens.llm.groq_client import OPENROUTER_CATALOG
from hacklens.graph.nodes import GraphRuntimeContext
from hacklens.graph.workflow import build_hacklens_graph
from hacklens.models.domain import ResearchRun, ResearchStatus, TeamProfile
from hacklens.persistence.checkpointer import get_sqlite_checkpointer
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
_run_last_event: dict[str, dict[str, Any]] = {}
_run_cancel_flags: set[str] = set()
_run_lock = threading.Lock()


def get_service() -> ResearchService:
    global _service
    if _service is None:
        _service = ResearchService()
    return _service


def _publish_event(run_id: str, event: dict[str, Any]) -> None:
    with _run_lock:
        _run_last_event[run_id] = event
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
        "has_openrouter": svc.settings.has_openrouter,
        "has_groq": svc.settings.has_groq,
        "has_tavily": svc.settings.has_tavily,
    }


@app.get("/api/stats")
def get_stats() -> dict[str, int]:
    svc = get_service()
    return svc.repo.get_dashboard_stats()


@app.get("/api/config")
def get_config() -> dict[str, Any]:
    svc = get_service()
    models: list[dict[str, str]] = []
    if svc.settings.has_openrouter:
        models.extend(OPENROUTER_CATALOG)
    if svc.settings.has_groq or not models:
        models.append(
            {"id": svc.settings.hacklens_llm_model, "label": svc.settings.hacklens_llm_model.split("/")[-1]}
        )
        models.append(
            {"id": svc.settings.hacklens_fast_model, "label": svc.settings.hacklens_fast_model.split("/")[-1]}
        )
    return {
        "models": models,
        "has_openrouter": svc.settings.has_openrouter,
        "has_groq": svc.settings.has_groq,
        "has_tavily": svc.settings.has_tavily,
        "competition_profiles": [
            {"id": p.profile_id, "name": p.name, "description": p.description}
            for p in DEFAULT_COMPETITION_PROFILES.values()
        ],
    }


@app.get("/api/team")
def get_team() -> dict[str, Any]:
    svc = get_service()
    return svc.ensure_default_team().model_dump(mode="json")


@app.put("/api/team")
def update_team(payload: TeamProfile) -> dict[str, Any]:
    svc = get_service()
    svc.repo.save_team_profile(payload)
    return payload.model_dump(mode="json")


def _serialize_run(run: ResearchRun) -> dict[str, Any]:
    data = run.model_dump(mode="json")
    data["status"] = run.research_status.value
    return data


@app.get("/api/runs")
def list_runs(limit: int = 20) -> list[dict[str, Any]]:
    svc = get_service()
    rows = svc.repo.list_runs(limit=limit)
    return [
        {
            "run": _serialize_run(run),
            "metrics": metrics.model_dump(mode="json") if metrics else None,
        }
        for run, metrics in rows
    ]


@app.post("/api/runs")
def create_run(payload: CreateRunRequest) -> dict[str, Any]:
    svc = get_service()
    team = svc.ensure_default_team()
    effective_theme = payload.hackathon_theme.strip() or payload.query.strip()
    run = ResearchRun(
        query=payload.query.strip(),
        hackathon_theme=effective_theme,
        competition_profile=payload.competition_profile,
        requested_batch_size=payload.requested_batch_size,
        team_id=team.team_id,
    )
    svc.repo.save_run(run)

    def _worker() -> None:
        budget = ExecutionBudget()
        ctx = GraphRuntimeContext(repo=svc.repo, settings=svc.settings, budget=budget)
        checkpointer = get_sqlite_checkpointer(svc.settings.hacklens_checkpoint_db_path)
        graph = build_hacklens_graph(ctx, checkpointer=checkpointer)

        initial_state: dict[str, Any] = {
            "run_id": run.run_id,
            "query": run.query,
            "original_user_input": run.query,
            "selected_theme": run.hackathon_theme,
            "hackathon_theme": run.hackathon_theme,
            "requested_batch_size": run.requested_batch_size,
            "competition_profile": run.competition_profile,
            "selected_sources": run.selected_sources,
            "team_id": run.team_id,
            "generate_hypotheses": payload.deep_research,
            "budget_dict": budget.model_dump(),
        }
        config: dict[str, Any] = {
            "configurable": {"thread_id": run.run_id},
            "max_concurrency": budget.max_concurrent_tasks,
        }

        _publish_event(run.run_id, {"type": "status", "status": "running", "stage": "initialize_run", "run_id": run.run_id})
        try:
            for chunk in graph.stream(initial_state, config=config, stream_mode="updates"):
                if isinstance(chunk, dict):
                    for node_name, node_out in chunk.items():
                        _publish_event(
                            run.run_id,
                            {
                                "type": "stage_update",
                                "run_id": run.run_id,
                                "stage": node_name,
                                "keys": list(node_out.keys()) if isinstance(node_out, dict) else [],
                            },
                        )
            updated = svc.repo.get_run(run.run_id)
            final_status = updated[0].research_status.value if updated else ResearchStatus.COMPLETED.value
            _publish_event(
                run.run_id,
                {"type": "done", "status": final_status, "run_id": run.run_id},
            )
        except Exception as exc:
            svc.repo.update_run_status(
                run.run_id,
                ResearchStatus.PARTIAL if svc.repo.list_problems(run.run_id) else ResearchStatus.FAILED,
                "error",
                metrics=ctx.current_metrics(),
                error_message=str(exc),
            )
            _publish_event(run.run_id, {"type": "error", "run_id": run.run_id, "message": str(exc)})

    threading.Thread(target=_worker, daemon=True).start()
    return {"run_id": run.run_id, "status": run.research_status.value, "query": run.query}


@app.post("/api/runs/{run_id}/resume")
def resume_run(run_id: str) -> dict[str, Any]:
    svc = get_service()
    existing = svc.repo.get_run(run_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Run not found")

    def _worker() -> None:
        _publish_event(run_id, {"type": "status", "status": "running", "stage": "resuming", "run_id": run_id})
        try:
            updated = svc.resume_run(run_id)
            final_status = updated.research_status.value if updated else ResearchStatus.FAILED.value
            _publish_event(run_id, {"type": "done", "status": final_status, "run_id": run_id})
        except Exception as exc:
            _publish_event(run_id, {"type": "error", "run_id": run_id, "message": str(exc)})

    threading.Thread(target=_worker, daemon=True).start()
    return {"run_id": run_id, "status": "resuming"}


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
        "run": _serialize_run(run),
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


@app.post("/api/uploads/analyze")
async def analyze_uploads(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    svc = get_service()
    payloads: list[UploadedFilePayload] = []
    for f in files:
        content = await f.read()
        payloads.append(
            UploadedFilePayload(
                filename=f.filename or "upload",
                content_type=f.content_type or "application/octet-stream",
                data=content,
            )
        )
    result = svc.analyze_uploaded_materials(payloads)
    return result.model_dump(mode="json")


@app.post("/api/runs/{run_id}/cancel")
def cancel_run(run_id: str) -> dict[str, Any]:
    svc = get_service()
    found = svc.repo.get_run(run_id)
    if not found:
        raise HTTPException(status_code=404, detail="Run not found")
    with _run_lock:
        _run_cancel_flags.add(run_id)
    svc.repo.update_run_status(run_id, ResearchStatus.CANCELLED, "cancelled")
    _publish_event(run_id, {"type": "done", "status": ResearchStatus.CANCELLED.value, "run_id": run_id})
    return {"run_id": run_id, "status": ResearchStatus.CANCELLED.value}


@app.post("/api/problems/{problem_id}/blueprint")
def create_blueprint(problem_id: str) -> dict[str, Any]:
    svc = get_service()
    bp = svc.generate_solution_blueprint(problem_id)
    if not bp:
        raise HTTPException(status_code=404, detail="Problem not found")
    return bp.model_dump(mode="json")


@app.get("/api/runs/{run_id}/events")
async def stream_events(run_id: str) -> StreamingResponse:
    q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=200)
    with _run_lock:
        _run_queues.setdefault(run_id, []).append(q)
        last_ev = _run_last_event.get(run_id)

    async def _event_gen():
        try:
            yield f"data: {json.dumps({'type': 'connected', 'run_id': run_id})}\n\n"
            if last_ev:
                yield f"data: {json.dumps(last_ev)}\n\n"
                if last_ev.get("type") in ("done", "error"):
                    return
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

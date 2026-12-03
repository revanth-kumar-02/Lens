"""Application service layer connecting Streamlit/CLI to LangGraph and SQLite."""

from __future__ import annotations

import logging
from typing import Any, Callable

from hacklens.agents.blueprint_generator import BlueprintGenerator
from hacklens.agents.document_intelligence import DocumentIntelligenceEngine, UploadedFilePayload
from hacklens.agents.theme_intelligence import ThemeIntelligenceEngine
from hacklens.agents.theme_resolver import ThemeResolver, collect_theme_options
from hacklens.config import ExecutionBudget, Settings, get_settings
from hacklens.graph.blueprint_graph import build_blueprint_graph
from hacklens.graph.nodes import GraphRuntimeContext
from hacklens.graph.workflow import build_hacklens_graph
from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import (
    DocumentExtractionResult,
    ResearchRun,
    ResearchStatus,
    SolutionBlueprint,
    TeamProfile,
    ThemeDiscoveryPlan,
    ThemeResolution,
)
from hacklens.persistence.checkpointer import get_sqlite_checkpointer
from hacklens.persistence.database import HackLensRepository
from hacklens.tools.search import SearchService

logger = logging.getLogger(__name__)


class ResearchService:
    """High-level orchestration service for starting, resuming, and inspecting runs."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_data_dirs()
        self.repo = HackLensRepository(db_path=self.settings.hacklens_db_path)

    def ensure_default_team(self) -> TeamProfile:
        teams = self.repo.list_team_profiles()
        if teams:
            return teams[0]
        default_team = TeamProfile()
        self.repo.save_team_profile(default_team)
        return default_team

    def analyze_uploaded_materials(
        self,
        files: list[UploadedFilePayload],
        manual_name: str = "",
        manual_theme: str = "",
    ) -> DocumentExtractionResult:
        """Analyze uploaded posters, screenshots, or PDFs with OCR/Vision/PDF intelligence."""
        llm = BudgetedGroqClient(settings=self.settings)
        engine = DocumentIntelligenceEngine(settings=self.settings, llm_client=llm)
        return engine.analyze_materials(
            files=files,
            manual_name=manual_name,
            manual_theme=manual_theme,
        )

    def generate_solution_blueprint(
        self,
        problem_id: str,
        team_id: str | None = None,
    ) -> SolutionBlueprint | None:
        """Research a problem statement via the dedicated Blueprint LangGraph workflow."""
        problem = self.repo.get_problem(problem_id)
        if not problem:
            return None
        team = self.ensure_default_team()
        if team_id:
            teams = self.repo.list_team_profiles()
            team = next((t for t in teams if t.team_id == team_id), team)
        evidence = self.repo.list_evidence(problem_id=problem_id)
        checkpointer = get_sqlite_checkpointer(self.settings.hacklens_checkpoint_db_path)
        graph = build_blueprint_graph(
            repo=self.repo,
            settings=self.settings,
            checkpointer=checkpointer,
        )
        final_state = graph.invoke(
            {
                "problem_id": problem.problem_id,
                "team_id": team.team_id,
                "problem_dict": problem.model_dump(),
                "team_dict": team.model_dump(),
                "evidence_dicts": [e.model_dump() for e in evidence],
            },
            config={"configurable": {"thread_id": f"bp_{problem.problem_id}"}},
        )
        return SolutionBlueprint.model_validate(final_state["blueprint_dict"])

    def regenerate_blueprint_section(
        self,
        blueprint: SolutionBlueprint,
        section_key: str,
        team_id: str | None = None,
    ) -> SolutionBlueprint | None:
        """Regenerate a single section of an existing SolutionBlueprint."""
        problem = self.repo.get_problem(blueprint.problem_id)
        if not problem:
            return None
        team = self.ensure_default_team()
        if team_id:
            teams = self.repo.list_team_profiles()
            team = next((t for t in teams if t.team_id == team_id), team)
        evidence = self.repo.list_evidence(problem_id=blueprint.problem_id)
        llm = BudgetedGroqClient(settings=self.settings)
        gen = BlueprintGenerator(llm_client=llm)
        updated = gen.regenerate_section(blueprint, section_key, problem, evidence, team)
        self.repo.save_blueprint(updated)
        return updated

    def resolve_theme_from_message(
        self,
        user_message: str,
        doc_extraction: DocumentExtractionResult | None = None,
        prior_options: list[str] | None = None,
        prior_selected_theme: str | None = None,
        uploaded_filenames: list[str] | None = None,
    ) -> ThemeResolution:
        """Resolve user intent, ordinal references, and exact hackathon theme."""
        options = collect_theme_options(doc_extraction) if doc_extraction else list(prior_options or [])
        ext_conf = doc_extraction.extraction_confidence if doc_extraction else 0.0
        llm = BudgetedGroqClient(settings=self.settings)
        resolver = ThemeResolver(llm_client=llm)
        return resolver.resolve(
            user_message=user_message,
            extracted_options=options,
            prior_selected_theme=prior_selected_theme,
            uploaded_filenames=uploaded_filenames,
            extraction_confidence=ext_conf,
        )

    def generate_theme_plan(
        self,
        theme: str,
        description: str = "",
        official_guidelines: str = "",
        competition_profile: str = "general_india",
        selected_sources: list[str] | None = None,
        search_budget: int = 40,
    ) -> ThemeDiscoveryPlan:
        """Generate a FR-00 ThemeDiscoveryPlan for HITL review before large-scale discovery."""
        llm = BudgetedGroqClient(settings=self.settings)
        engine = ThemeIntelligenceEngine(llm_client=llm)
        return engine.analyze_theme(
            theme=theme,
            description=description,
            official_guidelines=official_guidelines,
            competition_profile=competition_profile,
            selected_sources=selected_sources,
            search_budget=search_budget,
        )

    def start_research_run(
        self,
        query: str,
        hackathon_theme: str = "",
        hackathon_description: str = "",
        official_guidelines: str = "",
        requested_batch_size: int = 50,
        competition_profile: str = "general_india",
        selected_sources: list[str] | None = None,
        team_id: str | None = None,
        generate_hypotheses: bool = True,
        budget: ExecutionBudget | None = None,
        approved_theme_plan: ThemeDiscoveryPlan | None = None,
        document_extraction: DocumentExtractionResult | None = None,
    ) -> ResearchRun:
        """Create and execute a full HackLens research run with SQLite checkpointing."""
        self.ensure_default_team()
        effective_theme = hackathon_theme.strip() or query.strip()
        run = ResearchRun(
            query=query or effective_theme,
            hackathon_theme=effective_theme,
            hackathon_description=hackathon_description,
            official_guidelines=official_guidelines,
            requested_batch_size=min(50, max(1, requested_batch_size)),
            competition_profile=competition_profile,
            selected_sources=selected_sources or ["sih", "mygov", "iit_nit", "unstop", "devfolio", "startup_corp"],
            team_id=team_id,
        )
        self.repo.save_run(run)
        if document_extraction is not None:
            document_extraction.run_id = run.run_id
            self.repo.save_document_extraction(document_extraction)

        budget = budget or ExecutionBudget()
        ctx = GraphRuntimeContext(repo=self.repo, settings=self.settings, budget=budget)
        checkpointer = get_sqlite_checkpointer(self.settings.hacklens_checkpoint_db_path)
        graph = build_hacklens_graph(ctx, checkpointer=checkpointer)

        initial_state: dict[str, Any] = {
            "run_id": run.run_id,
            "query": run.query,
            "original_user_input": run.query,
            "selected_theme": run.hackathon_theme,
            "hackathon_theme": run.hackathon_theme,
            "hackathon_description": run.hackathon_description,
            "official_guidelines": run.official_guidelines,
            "requested_batch_size": run.requested_batch_size,
            "competition_profile": run.competition_profile,
            "selected_sources": run.selected_sources,
            "team_id": run.team_id,
            "generate_hypotheses": generate_hypotheses,
            "budget_dict": budget.model_dump(),
        }
        if document_extraction is not None:
            initial_state["uploaded_document_content"] = document_extraction.model_dump()
            initial_state["extracted_theme_options"] = collect_theme_options(document_extraction)
        if approved_theme_plan is not None:
            approved_theme_plan.run_id = run.run_id
            initial_state["theme_plan_dict"] = approved_theme_plan.model_dump()
        config: dict[str, Any] = {
            "configurable": {"thread_id": run.run_id},
            "max_concurrency": budget.max_concurrent_tasks,
        }

        try:
            graph.invoke(initial_state, config=config)
        except Exception as exc:
            logger.exception("Research run %s failed: %s", run.run_id, exc)
            self.repo.update_run_status(
                run.run_id,
                ResearchStatus.PARTIAL if self.repo.list_problems(run.run_id) else ResearchStatus.FAILED,
                "error",
                metrics=ctx.current_metrics(),
                error_message=str(exc),
            )
        updated = self.repo.get_run(run.run_id)
        return updated[0] if updated else run

    def resume_run(self, run_id: str, budget: ExecutionBudget | None = None) -> ResearchRun | None:
        """Resume an interrupted run from its LangGraph SQLite checkpoint."""
        existing = self.repo.get_run(run_id)
        if not existing:
            return None
        run, _ = existing
        budget = budget or ExecutionBudget()
        ctx = GraphRuntimeContext(repo=self.repo, settings=self.settings, budget=budget)
        checkpointer = get_sqlite_checkpointer(self.settings.hacklens_checkpoint_db_path)
        graph = build_hacklens_graph(ctx, checkpointer=checkpointer)
        config: dict[str, Any] = {
            "configurable": {"thread_id": run.run_id},
            "max_concurrency": budget.max_concurrent_tasks,
        }
        try:
            graph.invoke(None, config=config)
        except Exception as exc:
            logger.exception("Resume run %s failed: %s", run_id, exc)
            self.repo.update_run_status(
                run_id,
                ResearchStatus.PARTIAL,
                "resume_error",
                error_message=str(exc),
            )
        updated = self.repo.get_run(run_id)
        return updated[0] if updated else run

    def stream_research_run(
        self,
        query: str,
        hackathon_theme: str = "",
        hackathon_description: str = "",
        official_guidelines: str = "",
        requested_batch_size: int = 50,
        competition_profile: str = "general_india",
        selected_sources: list[str] | None = None,
        team_id: str | None = None,
        generate_hypotheses: bool = True,
        budget: ExecutionBudget | None = None,
        approved_theme_plan: ThemeDiscoveryPlan | None = None,
        document_extraction: DocumentExtractionResult | None = None,
        on_stage_update: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> ResearchRun:
        """Stream LangGraph node updates in real time for the conversational UI."""
        self.ensure_default_team()
        effective_theme = hackathon_theme.strip() or query.strip()
        run = ResearchRun(
            query=query or effective_theme,
            hackathon_theme=effective_theme,
            hackathon_description=hackathon_description,
            official_guidelines=official_guidelines,
            requested_batch_size=min(50, max(1, requested_batch_size)),
            competition_profile=competition_profile,
            selected_sources=selected_sources or ["sih", "mygov", "iit_nit", "unstop", "devfolio", "startup_corp"],
            team_id=team_id,
        )
        self.repo.save_run(run)
        if document_extraction is not None:
            document_extraction.run_id = run.run_id
            self.repo.save_document_extraction(document_extraction)

        budget = budget or ExecutionBudget()
        ctx = GraphRuntimeContext(repo=self.repo, settings=self.settings, budget=budget)
        checkpointer = get_sqlite_checkpointer(self.settings.hacklens_checkpoint_db_path)
        graph = build_hacklens_graph(ctx, checkpointer=checkpointer)

        initial_state: dict[str, Any] = {
            "run_id": run.run_id,
            "query": run.query,
            "original_user_input": run.query,
            "selected_theme": run.hackathon_theme,
            "hackathon_theme": run.hackathon_theme,
            "hackathon_description": run.hackathon_description,
            "official_guidelines": run.official_guidelines,
            "requested_batch_size": run.requested_batch_size,
            "competition_profile": run.competition_profile,
            "selected_sources": run.selected_sources,
            "team_id": run.team_id,
            "generate_hypotheses": generate_hypotheses,
            "budget_dict": budget.model_dump(),
        }
        if document_extraction is not None:
            initial_state["uploaded_document_content"] = document_extraction.model_dump()
            initial_state["extracted_theme_options"] = collect_theme_options(document_extraction)
        if approved_theme_plan is not None:
            approved_theme_plan.run_id = run.run_id
            initial_state["theme_plan_dict"] = approved_theme_plan.model_dump()

        config: dict[str, Any] = {
            "configurable": {"thread_id": run.run_id},
            "max_concurrency": budget.max_concurrent_tasks,
        }

        try:
            for chunk in graph.stream(initial_state, config=config, stream_mode="updates"):
                if isinstance(chunk, dict) and on_stage_update:
                    for node_name, node_out in chunk.items():
                        on_stage_update(node_name, node_out if isinstance(node_out, dict) else {})
        except Exception as exc:
            logger.exception("Streaming research run %s failed: %s", run.run_id, exc)
            self.repo.update_run_status(
                run.run_id,
                ResearchStatus.PARTIAL if self.repo.list_problems(run.run_id) else ResearchStatus.FAILED,
                "error",
                metrics=ctx.current_metrics(),
                error_message=str(exc),
            )

        updated = self.repo.get_run(run.run_id)
        return updated[0] if updated else run

    def answer_research_question(self, run_id: str, question: str) -> str:
        """Answer a follow-up question grounded in the run's persisted problems, evidence, and evaluations."""
        problems = self.repo.list_problems(run_id)
        evals = self.repo.list_evaluations(run_id)
        evidence = self.repo.list_evidence(run_id=run_id)
        if not problems:
            return "No problem statements have been discovered in this run yet."

        prob_map = {p.problem_id: p for p in problems}
        top_evals = sorted(evals, key=lambda e: e.competitive_readiness_score, reverse=True)[:5]
        context_lines = [
            f"- {prob_map[e.problem_id].title} (Readiness {e.competitive_readiness_score:.1f}/100, "
            f"Problem {e.problem_score:.1f}, Team {e.team_score:.1f}, {e.recommendation.value})"
            for e in top_evals
            if e.problem_id in prob_map
        ]
        ev_lines = [f"- [{ev.dimension}] {ev.extracted_claim} ({ev.source_url})" for ev in evidence[:10]]

        llm = BudgetedGroqClient(settings=self.settings)
        if llm.is_configured:
            try:
                return llm.invoke_text(
                    system_prompt=(
                        "You are HackLens AI's Research Assistant. Answer the user's question strictly "
                        "using the discovered problems and collected evidence below. Cite source URLs when relevant."
                    ),
                    user_prompt=(
                        f"Question: {question}\n\n"
                        f"Top Evaluated Problems:\n" + ("\n".join(context_lines) or "None") + "\n\n"
                        f"Collected Evidence:\n" + ("\n".join(ev_lines) or "None")
                    ),
                    fast=True,
                )
            except Exception as exc:
                logger.warning("Conversational Q&A fallback: %s", exc)

        return (
            f"Based on **{len(problems)}** discovered statements and **{len(evidence)}** evidence items:\n\n"
            + ("\n".join(context_lines[:3]) if context_lines else "Evaluation pending.")
        )

"""All 17 LangGraph infrastructure nodes for HackLens AI."""

from __future__ import annotations

import hashlib
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from hacklens.agents.factory import DynamicAgentFactory
from hacklens.agents.planner import InvestigationPlanner
from hacklens.agents.runner import DynamicAgentRunner
from hacklens.agents.theme_intelligence import ThemeIntelligenceEngine
from hacklens.config import ExecutionBudget, Settings
from hacklens.evaluation.evidence_engine import EvidenceAssessment, assess_evidence
from hacklens.evaluation.problem_scorer import score_problem_statement
from hacklens.evaluation.ranker import build_final_evaluation, export_ranked_markdown
from hacklens.evaluation.solution_validator import (
    generate_solution_hypothesis,
    validate_solution_proposal,
)
from hacklens.evaluation.team_assessor import assess_team_feasibility
from hacklens.graph.state import HackLensState, TaskWorkerInput
from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import (
    AgentExecutionStatus,
    AgentTask,
    Evaluation,
    Evidence,
    ProblemStatement,
    ReplanEvent,
    ResearchStatus,
    RunMetrics,
    SolutionProposal,
    TeamProfile,
    ThemeDiscoveryPlan,
)
from hacklens.models.scoring import CriterionScore
from hacklens.persistence.database import HackLensRepository
from hacklens.tools.extract import ContentExtractor, sanitize_untrusted_text
from hacklens.tools.registry import ToolRegistry
from hacklens.tools.search import SearchService
from hacklens.tools.source_registry import HACKATHON_SOURCES, classify_source_provenance

logger = logging.getLogger(__name__)


class GraphRuntimeContext:
    """Shared runtime dependencies injected into graph nodes."""

    def __init__(
        self,
        repo: HackLensRepository,
        settings: Settings,
        budget: ExecutionBudget,
    ) -> None:
        self.repo = repo
        self.settings = settings
        self.budget = budget
        self.llm = BudgetedGroqClient(settings=settings, budget=budget)
        self.search = SearchService(settings=settings, budget=budget)
        self.extractor = ContentExtractor(settings=settings)
        self.tool_registry = ToolRegistry(self.search, self.extractor)
        self.factory = DynamicAgentFactory(budget=budget)
        self.planner = InvestigationPlanner(factory=self.factory, llm_client=self.llm)
        self.runner = DynamicAgentRunner(tool_registry=self.tool_registry, llm_client=self.llm)
        self.theme_engine = ThemeIntelligenceEngine(llm_client=self.llm)
        self.start_time = time.monotonic()

    def current_metrics(self, replan_cycles: int = 0, tasks_done: int = 0, tasks_failed: int = 0) -> RunMetrics:
        return RunMetrics(
            llm_calls=self.llm.llm_calls,
            tokens_used=self.llm.tokens_used,
            search_calls=self.search.search_calls,
            agents_instantiated=self.factory.instantiated_count,
            tasks_completed=tasks_done,
            tasks_failed=tasks_failed,
            replan_cycles_used=replan_cycles,
            elapsed_seconds=round(time.monotonic() - self.start_time, 2),
            search_provider_metrics=self.search.orchestrator.get_metrics_summary(),
        )


def _normalize_dedup_key(title: str, competition: str) -> str:
    clean = re.sub(r"[^a-z0-9\s]", "", f"{title} {competition}".lower())
    tokens = sorted(set(clean.split()))
    digest = hashlib.sha1(" ".join(tokens).encode("utf-8")).hexdigest()[:16]
    return digest


def make_nodes(ctx: GraphRuntimeContext) -> dict[str, Any]:
    """Build the 17 LangGraph node callables bound to GraphRuntimeContext."""

    def initialize_run(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.DISCOVERING, "initialize_run")
        return {
            "current_stage": "initialize_run",
            "replan_cycle": state.get("replan_cycle", 0),
            "discovery_replan_cycle": state.get("discovery_replan_cycle", 0),
        }

    def interpret_theme(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.DISCOVERING, "interpret_theme")
        existing_dict = state.get("theme_plan_dict")
        if existing_dict:
            plan = ThemeDiscoveryPlan.model_validate(existing_dict)
            plan.run_id = run_id
        else:
            theme = (
                state.get("selected_theme")
                or state.get("hackathon_theme")
                or state.get("query", "")
            )
            plan = ctx.theme_engine.analyze_theme(
                theme=theme,
                description=state.get("hackathon_description", ""),
                official_guidelines=state.get("official_guidelines", ""),
                competition_profile=state.get("competition_profile", "general_india"),
                selected_sources=state.get("selected_sources") or list(HACKATHON_SOURCES.keys()),
                search_budget=ctx.budget.search_budget,
                run_id=run_id,
            )
        val_res = ctx.theme_engine.validate_domains(plan.interpretation.theme, plan.domains)
        ctx.repo.save_theme_plan(plan)
        return {
            "selected_theme": plan.interpretation.theme,
            "domain_analysis": [d.model_dump() for d in plan.domains],
            "domain_validation": val_res.model_dump(),
            "search_strategy": plan.search_strategy,
            "theme_plan_dict": plan.model_dump(),
            "current_stage": "interpret_theme",
        }

    def discover_sources(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.DISCOVERING, "discover_sources")
        selected = state.get("selected_sources") or list(HACKATHON_SOURCES.keys())
        plan_dict = state.get("theme_plan_dict")

        planned_queries: list[dict[str, Any]] = []
        if plan_dict:
            plan = ThemeDiscoveryPlan.model_validate(plan_dict)
            sorted_domains = sorted(
                [d for d in plan.domains if not d.deprioritized],
                key=lambda d: (d.search_priority, -d.relevance_score),
            )
            for dom in sorted_domains:
                for sid in selected:
                    src = HACKATHON_SOURCES.get(sid)
                    if not src:
                        continue
                    queries_for_src = dom.source_queries.get(sid) or [
                        f'{src.base_queries[0]} {dom.name}' if src.base_queries else dom.name
                    ]
                    for q in queries_for_src[:1]:
                        planned_queries.append(
                            {
                                "source_id": src.source_id,
                                "source_name": src.name,
                                "competition": src.name,
                                "category": dom.name,
                                "domain_name": dom.name,
                                "keywords": list(dom.keywords),
                                "domains": list(src.domains),
                                "query": q,
                            }
                        )
        else:
            user_query = state.get("query", "").strip()
            for src_id in selected:
                src = HACKATHON_SOURCES.get(src_id)
                if not src:
                    continue
                for base_q in src.base_queries:
                    q = f"{user_query} {base_q}".strip() if user_query else base_q
                    planned_queries.append(
                        {
                            "source_id": src.source_id,
                            "source_name": src.name,
                            "competition": src.name,
                            "category": src.category,
                            "domain_name": src.category,
                            "domains": list(src.domains),
                            "query": q,
                        }
                    )
        return {
            "discovered_queries": planned_queries,
            "current_stage": "discover_sources",
        }

    def collect_problem_statements(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.DISCOVERING, "collect_problem_statements")
        target_batch = min(50, max(1, int(state.get("requested_batch_size", 50))))
        queries = state.get("discovered_queries", [])
        raw_records: list[dict[str, Any]] = list(state.get("raw_records", []))
        q_by_dom: dict[str, int] = dict(state.get("queries_by_domain", {}))
        r_by_dom: dict[str, int] = dict(state.get("results_by_domain", {}))

        per_query = max(3, min(10, (target_batch // max(1, len(queries))) + 2))
        max_workers = max(1, min(ctx.budget.max_concurrent_tasks, len(queries) or 1))

        def _run_query(q_info: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
            res_list: list[dict[str, Any]] = []
            try:
                results = ctx.search.search(
                    query=q_info["query"],
                    max_results=per_query,
                    domain_keywords=q_info.get("keywords", []),
                )
                for r in results:
                    if not r.url or not r.title:
                        continue
                    res_list.append(
                        {
                            "title": r.title,
                            "description": r.snippet,
                            "source_url": r.url,
                            "publication_date": r.published_date,
                            "competition": q_info["competition"],
                            "theme": q_info["category"],
                            "organizer": q_info["source_name"],
                        }
                    )
            except Exception as exc:
                logger.warning("Discovery query failed (%s): %s", q_info["query"], exc)
            return q_info, res_list

        # Reserve at most 40% of remaining search budget for discovery so investigation agents aren't starved
        discovery_cap = max(4, int(ctx.budget.search_budget * 0.4))
        remaining_budget = max(0, ctx.budget.search_budget - ctx.search.search_calls)
        budget_capped_queries = queries[: min(discovery_cap, remaining_budget)]
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = [executor.submit(_run_query, qi) for qi in budget_capped_queries]
            for fut in as_completed(futures):
                q_info, recs = fut.result()
                dname = q_info.get("domain_name", q_info.get("category", "General"))
                q_by_dom[dname] = q_by_dom.get(dname, 0) + 1
                r_by_dom[dname] = r_by_dom.get(dname, 0) + len(recs)
                raw_records.extend(recs)
                if len(raw_records) >= target_batch * 2:
                    break

        return {
            "raw_records": raw_records,
            "queries_by_domain": q_by_dom,
            "results_by_domain": r_by_dom,
            "current_stage": "collect_problem_statements",
        }

    def normalize_records(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.DISCOVERING, "normalize_records")
        plan_dict = state.get("theme_plan_dict")
        plan = ThemeDiscoveryPlan.model_validate(plan_dict) if plan_dict else None

        normalized: list[dict[str, Any]] = []
        for raw in state.get("raw_records", []):
            title = sanitize_untrusted_text(raw.get("title", ""), max_chars=220)
            desc = sanitize_untrusted_text(raw.get("description", ""), max_chars=2000)
            url = str(raw.get("source_url", "")).strip()
            if not title or not url:
                continue
            is_official, ver_status = classify_source_provenance(url)
            comp = str(raw.get("competition", "Indian Hackathon")).strip()
            prob = ProblemStatement(
                run_id=run_id,
                title=title,
                description=desc or title,
                organizer=str(raw.get("organizer", "Unknown Organizer")),
                competition=comp,
                theme=str(raw.get("theme", "General")),
                source_url=url,
                is_official_source=is_official,
                publication_date=raw.get("publication_date"),
                verification_status=ver_status,
                deduplication_key=_normalize_dedup_key(title, comp),
            )
            if plan is not None:
                rel_score, matched = ctx.theme_engine.score_theme_relevance(prob, plan)
                prob.theme_relevance_score = rel_score
                prob.matched_domains = matched
            normalized.append(prob.model_dump())

        return {
            "problems": normalized,
            "current_stage": "normalize_records",
        }

    def deduplicate_records(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        target_batch = min(50, max(1, int(state.get("requested_batch_size", 50))))
        seen_urls: set[str] = set()
        by_key: dict[str, ProblemStatement] = {}

        for p_dict in state.get("problems", []):
            p = ProblemStatement.model_validate(p_dict)
            if p.source_url in seen_urls:
                continue
            seen_urls.add(p.source_url)
            existing = by_key.get(p.deduplication_key)
            if existing is None:
                by_key[p.deduplication_key] = p
            elif p.is_official_source and not existing.is_official_source:
                by_key[p.deduplication_key] = p

        deduped = list(by_key.values())[:target_batch]
        ctx.repo.save_problems(deduped)
        return {
            "problems": [p.model_dump() for p in deduped],
            "current_stage": "deduplicate_records",
        }

    def screen_candidates(state: HackLensState) -> dict[str, Any]:
        plan_dict = state.get("theme_plan_dict")
        plan = ThemeDiscoveryPlan.model_validate(plan_dict) if plan_dict else None
        target_batch = min(50, max(1, int(state.get("requested_batch_size", 50))))

        screened: list[ProblemStatement] = []
        passed_count = 0
        for p_dict in state.get("problems", []):
            p = ProblemStatement.model_validate(p_dict)
            if len(p.title.strip()) < 8 or len(p.description.strip()) < 20:
                p.screening_passed = False
                p.screening_notes = "Insufficient problem description for deep investigation."
            elif plan is not None and p.theme_relevance_score < 0.12:
                p.screening_passed = False
                p.screening_notes = (
                    f"Rejected: off-theme (relevance {p.theme_relevance_score:.2f} < 0.12)."
                )
            else:
                p.screening_passed = True
                p.screening_notes = "Passed initial quality, provenance, and theme-relevance screen."
                passed_count += 1
            screened.append(p)
        ctx.repo.save_problems(screened)

        needs_disc_replan = False
        updated_plan_dict = plan_dict
        if plan is not None:
            remaining_search = max(0, ctx.budget.search_budget - ctx.search.search_calls)
            _, uncovered = ctx.theme_engine.compute_coverage_and_replan(
                plan=plan,
                problems=screened,
                queries_by_domain=state.get("queries_by_domain", {}),
                results_by_domain=state.get("results_by_domain", {}),
                remaining_search_budget=remaining_search,
            )
            ctx.repo.save_theme_plan(plan)
            updated_plan_dict = plan.model_dump()
            disc_cycle = state.get("discovery_replan_cycle", 0)
            if passed_count < target_batch and uncovered and disc_cycle < 1 and remaining_search > 0:
                needs_disc_replan = True

        return {
            "problems": [p.model_dump() for p in screened],
            "theme_plan_dict": updated_plan_dict,
            "needs_discovery_replan": needs_disc_replan,
            "current_stage": "screen_candidates",
        }

    def replan_discovery(state: HackLensState) -> dict[str, Any]:
        next_cycle = state.get("discovery_replan_cycle", 0) + 1
        selected = state.get("selected_sources") or list(HACKATHON_SOURCES.keys())
        plan = ThemeDiscoveryPlan.model_validate(state["theme_plan_dict"])
        uncovered_domains = [
            d for d in plan.domains
            if not d.deprioritized and any(s.domain_name == d.name and s.status == "uncovered" for s in plan.coverage_stats)
        ]
        replan_queries: list[dict[str, Any]] = []
        for dom in uncovered_domains[:3]:
            for sid in selected[:2]:
                src = HACKATHON_SOURCES.get(sid)
                if not src:
                    continue
                q = f'{src.base_queries[0]} "{dom.name}"' if src.base_queries else dom.name
                replan_queries.append(
                    {
                        "source_id": src.source_id,
                        "source_name": src.name,
                        "competition": src.name,
                        "category": dom.name,
                        "domain_name": dom.name,
                        "domains": list(src.domains),
                        "query": q,
                    }
                )
        return {
            "discovered_queries": replan_queries,
            "discovery_replan_cycle": next_cycle,
            "needs_discovery_replan": False,
            "current_stage": "replan_discovery",
        }

    def create_investigation_plan(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.INVESTIGATING, "create_investigation_plan")
        problems = [
            ProblemStatement.model_validate(p)
            for p in state.get("problems", [])
            if p.get("screening_passed", True)
        ]

        # Cap tasks per problem based on batch size & budget
        tasks_per_problem = 4 if len(problems) <= 10 else (2 if len(problems) <= 25 else 1)
        pending_tasks: list[dict[str, Any]] = []
        for prob in problems:
            tasks = ctx.planner.plan_initial_tasks(
                run_id=run_id,
                problem=prob,
                max_tasks_per_problem=tasks_per_problem,
            )
            for t in tasks:
                ctx.repo.save_agent_task(t)
                pending_tasks.append(t.model_dump())

        return {
            "pending_tasks": pending_tasks,
            "current_stage": "create_investigation_plan",
        }

    def dispatch_dynamic_tasks(state: HackLensState) -> dict[str, Any]:
        # Pass-through marker node before Send() conditional edge fan-out
        return {"current_stage": "dispatch_dynamic_tasks"}

    def execute_investigation_task(worker_input: TaskWorkerInput) -> dict[str, Any]:
        task = AgentTask.model_validate(worker_input["task_dict"])
        problem = ProblemStatement.model_validate(worker_input["problem_dict"])
        try:
            updated_task, ev_items = ctx.runner.run_task(task, problem)
        except Exception as exc:
            logger.error("Task %s failed: %s", task.task_id, exc)
            task.task_status = AgentExecutionStatus.FAILED
            task.agent_spec.execution_status = AgentExecutionStatus.FAILED
            task.output = {"error": str(exc)}
            ctx.repo.save_agent_task(task)
            return {
                "completed_tasks": [task.model_dump()],
                "collected_evidence": [],
                "errors": [f"Task {task.task_id} failed: {exc}"],
            }

        ctx.repo.save_agent_task(updated_task)
        if ev_items:
            ctx.repo.save_evidence_batch(ev_items)
        return {
            "completed_tasks": [updated_task.model_dump()],
            "collected_evidence": [e.model_dump() for e in ev_items],
        }

    def aggregate_evidence(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        completed = state.get("completed_tasks", [])
        done_count = sum(1 for t in completed if t.get("task_status") == AgentExecutionStatus.COMPLETED.value)
        fail_count = sum(1 for t in completed if t.get("task_status") == AgentExecutionStatus.FAILED.value)
        metrics = ctx.current_metrics(
            replan_cycles=state.get("replan_cycle", 0),
            tasks_done=done_count,
            tasks_failed=fail_count,
        )
        ctx.repo.update_run_status(run_id, ResearchStatus.INVESTIGATING, "aggregate_evidence", metrics=metrics)
        return {
            "current_stage": "aggregate_evidence",
            "metrics_dict": metrics.model_dump(),
        }

    def evaluate_evidence(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        problems = [ProblemStatement.model_validate(p) for p in state.get("problems", [])]
        all_evidence = [Evidence.model_validate(e) for e in state.get("collected_evidence", [])]

        ev_by_prob: dict[str, list[Evidence]] = {}
        for ev in all_evidence:
            ev_by_prob.setdefault(ev.problem_id, []).append(ev)

        assessments_dict: dict[str, dict[str, Any]] = {}
        gaps_by_prob: dict[str, list[str]] = {}
        any_gaps = False

        for prob in problems:
            if not prob.screening_passed:
                continue
            p_ev = ev_by_prob.get(prob.problem_id, [])
            assessment = assess_evidence(prob, p_ev)
            if p_ev:
                ctx.repo.save_evidence_batch(p_ev)
            assessments_dict[prob.problem_id] = {
                "evidence_coverage": assessment.evidence_coverage,
                "confidence": assessment.confidence,
                "covered_dimensions": assessment.covered_dimensions,
                "missing_dimensions": assessment.missing_dimensions,
                "contradictions_found": assessment.contradictions_found,
                "stale_count": assessment.stale_count,
                "evidence_gaps": assessment.evidence_gaps,
            }
            if assessment.evidence_gaps:
                gaps_by_prob[prob.problem_id] = assessment.evidence_gaps
                any_gaps = True

        cycle = state.get("replan_cycle", 0)
        can_replan = (
            any_gaps
            and cycle < ctx.budget.max_replan_cycles
            and ctx.factory.instantiated_count < ctx.budget.max_agent_instances
            and ctx.search.search_calls < ctx.budget.search_budget
        )

        return {
            "evidence_assessments": assessments_dict,
            "evidence_gaps_by_problem": gaps_by_prob,
            "needs_replan": can_replan,
            "current_stage": "evaluate_evidence",
        }

    def replan_investigation(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        next_cycle = state.get("replan_cycle", 0) + 1
        ctx.repo.update_run_status(run_id, ResearchStatus.REPLANNING, "replan_investigation")

        problems_map = {p["problem_id"]: ProblemStatement.model_validate(p) for p in state.get("problems", [])}
        all_evidence = [Evidence.model_validate(e) for e in state.get("collected_evidence", [])]
        ev_by_prob: dict[str, list[Evidence]] = {}
        for ev in all_evidence:
            ev_by_prob.setdefault(ev.problem_id, []).append(ev)

        new_tasks: list[dict[str, Any]] = []
        new_events: list[dict[str, Any]] = []

        for prob_id, gaps in state.get("evidence_gaps_by_problem", {}).items():
            prob = problems_map.get(prob_id)
            if not prob or not gaps:
                continue
            spawned = ctx.planner.plan_replan_tasks(
                run_id=run_id,
                problem=prob,
                evidence_gaps=gaps,
                existing_evidence=ev_by_prob.get(prob_id, []),
            )
            if spawned:
                for t in spawned:
                    ctx.repo.save_agent_task(t)
                    new_tasks.append(t.model_dump())
                event = ReplanEvent(
                    run_id=run_id,
                    problem_id=prob_id,
                    cycle_number=next_cycle,
                    evidence_gap="; ".join(gaps[:2]),
                    spawned_roles=[t.role for t in spawned],
                )
                ctx.repo.save_replan_event(event)
                new_events.append(event.model_dump())

        return {
            "pending_tasks": new_tasks,
            "replan_cycle": next_cycle,
            "replan_events": new_events,
            "needs_replan": False,
            "current_stage": "replan_investigation",
        }

    def score_problem(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.EVALUATING, "score_problem")
        problems = [ProblemStatement.model_validate(p) for p in state.get("problems", [])]
        all_evidence = [Evidence.model_validate(e) for e in state.get("collected_evidence", [])]
        ev_by_prob: dict[str, list[Evidence]] = {}
        for ev in all_evidence:
            ev_by_prob.setdefault(ev.problem_id, []).append(ev)

        scores: dict[str, dict[str, Any]] = {}
        for prob in problems:
            total, criteria, risk_sum, crit_risks = score_problem_statement(
                prob, ev_by_prob.get(prob.problem_id, []), llm_client=ctx.llm
            )
            scores[prob.problem_id] = {
                "problem_score": total,
                "criteria": [c.model_dump() for c in criteria],
                "risk_summary": risk_sum,
                "critical_risks": crit_risks,
            }
        return {"problem_scores": scores, "current_stage": "score_problem"}

    def validate_solution(state: HackLensState) -> dict[str, Any]:
        problems = [ProblemStatement.model_validate(p) for p in state.get("problems", [])]
        all_evidence = [Evidence.model_validate(e) for e in state.get("collected_evidence", [])]
        ev_by_prob: dict[str, list[Evidence]] = {}
        for ev in all_evidence:
            ev_by_prob.setdefault(ev.problem_id, []).append(ev)

        user_solutions_map = state.get("user_solutions") or {}
        gen_hypotheses = bool(state.get("generate_hypotheses", False))
        validations: dict[str, dict[str, Any]] = {}

        for prob in problems:
            p_ev = ev_by_prob.get(prob.problem_id, [])
            sol_dicts = user_solutions_map.get(prob.problem_id, [])
            sol: SolutionProposal | None = None
            if sol_dicts:
                sol = SolutionProposal.model_validate(sol_dicts[0])
            elif gen_hypotheses and prob.screening_passed:
                sol = generate_solution_hypothesis(prob, p_ev, llm_client=ctx.llm)
                ctx.repo.save_solution_proposal(sol)

            if sol is not None:
                s_score, s_crit, diff_sum, rej = validate_solution_proposal(
                    prob, sol, p_ev, llm_client=ctx.llm
                )
                validations[prob.problem_id] = {
                    "solution": sol.model_dump(),
                    "solution_score": s_score,
                    "criteria": [c.model_dump() for c in s_crit],
                    "differentiation_summary": diff_sum,
                    "rejection_reasons": rej,
                }
        return {"solution_validations": validations, "current_stage": "validate_solution"}

    def assess_team_feasibility_node(state: HackLensState) -> dict[str, Any]:
        teams = ctx.repo.list_team_profiles()
        team_id = state.get("team_id")
        team = next((t for t in teams if t.team_id == team_id), None) if team_id else None
        if team is None:
            team = teams[0] if teams else TeamProfile()

        problems = [ProblemStatement.model_validate(p) for p in state.get("problems", [])]
        sol_vals = state.get("solution_validations", {})
        team_results: dict[str, dict[str, Any]] = {}

        for prob in problems:
            sol_entry = sol_vals.get(prob.problem_id)
            sol = SolutionProposal.model_validate(sol_entry["solution"]) if sol_entry else None
            t_score, t_crit, t_risks = assess_team_feasibility(prob, team, solution=sol)
            team_results[prob.problem_id] = {
                "team_score": t_score,
                "criteria": [c.model_dump() for c in t_crit],
                "team_risks": t_risks,
            }
        return {"team_assessments": team_results, "current_stage": "assess_team_feasibility"}

    def rank_candidates(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        comp_profile = state.get("competition_profile", "general_india")
        problems = [ProblemStatement.model_validate(p) for p in state.get("problems", [])]
        assessments = state.get("evidence_assessments", {})
        p_scores = state.get("problem_scores", {})
        s_vals = state.get("solution_validations", {})
        t_assess = state.get("team_assessments", {})

        eval_objs: list[Evaluation] = []
        for prob in problems:
            pid = prob.problem_id
            a_raw = assessments.get(pid, {})
            ev_ass = EvidenceAssessment(
                evidence_coverage=a_raw.get("evidence_coverage", 0.0),
                confidence=a_raw.get("confidence", 0.1),
                covered_dimensions=a_raw.get("covered_dimensions", []),
                missing_dimensions=a_raw.get("missing_dimensions", []),
                contradictions_found=a_raw.get("contradictions_found", 0),
                stale_count=a_raw.get("stale_count", 0),
                evidence_gaps=a_raw.get("evidence_gaps", []),
            )
            ps = p_scores.get(pid, {})
            ta = t_assess.get(pid, {})
            sv = s_vals.get(pid)

            p_crit = [CriterionScore.model_validate(c) for c in ps.get("criteria", [])]
            t_crit = [CriterionScore.model_validate(c) for c in ta.get("criteria", [])]
            s_crit = [CriterionScore.model_validate(c) for c in sv.get("criteria", [])] if sv else None
            sol_obj = SolutionProposal.model_validate(sv["solution"]) if sv else None

            ev_obj = build_final_evaluation(
                run_id=run_id,
                problem=prob,
                evidence_assessment=ev_ass,
                problem_score=ps.get("problem_score", 0.0),
                problem_breakdown=p_crit,
                team_score=ta.get("team_score", 0.0),
                team_breakdown=t_crit,
                team_risks=ta.get("team_risks", []),
                risk_summary=ps.get("risk_summary", ""),
                critical_risks=ps.get("critical_risks", []),
                competition_profile_id=comp_profile,
                solution=sol_obj,
                solution_score=sv.get("solution_score") if sv else None,
                solution_breakdown=s_crit,
                solution_rejections=sv.get("rejection_reasons") if sv else None,
            )
            ctx.repo.save_evaluation(ev_obj)
            eval_objs.append(ev_obj)

        eval_objs.sort(key=lambda e: e.competitive_readiness_score, reverse=True)
        return {
            "evaluations": [e.model_dump() for e in eval_objs],
            "current_stage": "rank_candidates",
        }

    def generate_final_report(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        problems_map = {
            p["problem_id"]: ProblemStatement.model_validate(p)
            for p in state.get("problems", [])
        }
        evals = [Evaluation.model_validate(e) for e in state.get("evaluations", [])]
        report_md = export_ranked_markdown(problems_map, evals)

        completed = state.get("completed_tasks", [])
        done_count = sum(1 for t in completed if t.get("task_status") == AgentExecutionStatus.COMPLETED.value)
        fail_count = sum(1 for t in completed if t.get("task_status") == AgentExecutionStatus.FAILED.value)
        metrics = ctx.current_metrics(
            replan_cycles=state.get("replan_cycle", 0),
            tasks_done=done_count,
            tasks_failed=fail_count,
        )
        ctx.repo.update_run_status(
            run_id,
            ResearchStatus.COMPLETED,
            "generate_final_report",
            metrics=metrics,
        )
        return {
            "final_report_markdown": report_md,
            "metrics_dict": metrics.model_dump(),
            "current_stage": "generate_final_report",
        }

    return {
        "initialize_run": initialize_run,
        "interpret_theme": interpret_theme,
        "discover_sources": discover_sources,
        "collect_problem_statements": collect_problem_statements,
        "normalize_records": normalize_records,
        "deduplicate_records": deduplicate_records,
        "screen_candidates": screen_candidates,
        "replan_discovery": replan_discovery,
        "create_investigation_plan": create_investigation_plan,
        "dispatch_dynamic_tasks": dispatch_dynamic_tasks,
        "execute_investigation_task": execute_investigation_task,
        "aggregate_evidence": aggregate_evidence,
        "evaluate_evidence": evaluate_evidence,
        "replan_investigation": replan_investigation,
        "score_problem": score_problem,
        "validate_solution": validate_solution,
        "assess_team_feasibility": assess_team_feasibility_node,
        "rank_candidates": rank_candidates,
        "generate_final_report": generate_final_report,
    }

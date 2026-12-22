"""All 17 LangGraph infrastructure nodes for HackLens AI."""

from __future__ import annotations

import hashlib
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from hacklens.agents.discovery_classifier import (
    classify_discovery_record,
    compute_discovery_quality_metrics,
    deduplicate_semantic_records,
    is_provisional_opportunity_candidate,
    link_research_evidence,
)
from hacklens.agents.discovery_quality import (
    check_deterministic_noise,
    clean_content_text,
    clean_title,
    compute_content_hash,
    normalize_url,
)
from hacklens.agents.discovery_scheduler import (
    build_3d_query_pool,
    select_next_adaptive_batch,
)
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
    CompetitionProblemStatement,
    Evaluation,
    Evidence,
    ProblemStatement,
    RealWorldProblemOpportunity,
    ReplanEvent,
    ResearchStatus,
    RunMetrics,
    ScheduledDiscoveryQuery,
    SolutionProposal,
    SupportingResearchEvidence,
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
        executed_set = {q.strip().lower() for q in state.get("executed_queries", [])}

        planned_queries: list[dict[str, Any]] = []
        if plan_dict:
            plan = ThemeDiscoveryPlan.model_validate(plan_dict)
            pool = build_3d_query_pool(
                plan=plan,
                selected_sources=selected,
                executed_queries=executed_set,
            )
            planned_queries = [q.model_dump() for q in pool]
        else:
            user_query = state.get("query", "").strip()
            seen_q: set[str] = set(executed_set)
            for src_id in selected:
                src = HACKATHON_SOURCES.get(src_id)
                if not src:
                    continue
                for base_q in src.base_queries:
                    q = f"{user_query} {base_q}".strip() if user_query else base_q
                    norm_q = q.strip().lower()
                    if norm_q in seen_q:
                        continue
                    seen_q.add(norm_q)
                    planned_queries.append(
                        ScheduledDiscoveryQuery(
                            domain_id="general",
                            domain_name=src.category,
                            source_id=src.source_id,
                            source_name=src.name,
                            competition=src.name,
                            search_strategy="competition_problem_statements",
                            query=q,
                            priority=1.0,
                            expected_record_categories=["competition_problem_statement"],
                            domains=list(src.domains),
                        ).model_dump()
                    )
        return {
            "discovered_queries": planned_queries,
            "current_stage": "discover_sources",
        }

    def collect_problem_statements(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.DISCOVERING, "collect_problem_statements")
        target_batch = min(50, max(1, int(state.get("requested_batch_size", 50))))
        raw_pool = state.get("discovered_queries", [])
        executed_queries: list[str] = list(state.get("executed_queries", []))
        executed_specs: list[dict[str, Any]] = list(state.get("executed_query_specs", []))
        executed_set = {q.strip().lower() for q in executed_queries}
        raw_records: list[dict[str, Any]] = list(state.get("raw_records", []))
        q_by_dom: dict[str, int] = dict(state.get("queries_by_domain", {}))
        r_by_dom: dict[str, int] = dict(state.get("results_by_domain", {}))

        pool: list[ScheduledDiscoveryQuery] = []
        for qi in raw_pool:
            q_text = str(qi.get("query", "")).strip()
            if not q_text or q_text.lower() in executed_set:
                continue
            if "domain_id" in qi and "search_strategy" in qi:
                pool.append(ScheduledDiscoveryQuery.model_validate(qi))
            else:
                pool.append(
                    ScheduledDiscoveryQuery(
                        domain_id=str(qi.get("domain_id", "dom")),
                        domain_name=str(qi.get("domain_name", qi.get("category", "General"))),
                        source_id=str(qi.get("source_id", "sih")),
                        source_name=str(qi.get("source_name", "Hackathon Source")),
                        competition=str(qi.get("competition", "Indian Hackathon")),
                        search_strategy=str(qi.get("search_strategy", qi.get("strategy", "competition_problem_statements"))),
                        query=q_text,
                        keywords=list(qi.get("keywords", [])),
                        domains=list(qi.get("domains", [])),
                    )
                )

        # Adaptive mini-batch execution loop (recalculates priorities after each batch)
        discovery_cap = ctx.budget.discovery_max_queries or max(5, int(ctx.budget.search_budget * 0.45))
        remaining_budget = max(0, ctx.budget.search_budget - ctx.search.search_calls)
        max_to_run = min(discovery_cap, remaining_budget, len(pool))
        per_query = max(4, min(10, (target_batch // max(1, max_to_run or 1)) + 3))
        disc_t0 = time.monotonic()

        source_counts: dict[str, int] = {}
        strategy_counts: dict[str, int] = {}
        source_yields: dict[str, float] = {}
        for sp in executed_specs:
            sid = sp.get("source_id", "")
            st = sp.get("search_strategy", "")
            if sid:
                source_counts[sid] = source_counts.get(sid, 0) + 1
                rcnt = int(sp.get("result_count", 0))
                source_yields[sid] = 0.8 if rcnt > 0 else 0.15
            if st:
                strategy_counts[st] = strategy_counts.get(st, 0) + 1

        category_counts: dict[str, int] = {
            "competition_problem_statement": len(state.get("competition_problem_statements", [])),
            "real_world_opportunity": len(state.get("real_world_opportunities", [])),
            "supporting_research_evidence": len(state.get("supporting_research_evidence", [])),
        }

        def _run_query(q_spec: ScheduledDiscoveryQuery) -> tuple[ScheduledDiscoveryQuery, list[dict[str, Any]]]:
            res_list: list[dict[str, Any]] = []
            try:
                results = ctx.search.search(
                    query=q_spec.query,
                    max_results=per_query,
                    domain_keywords=q_spec.keywords,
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
                            "competition": q_spec.competition or q_spec.source_name,
                            "theme": q_spec.domain_name,
                            "organizer": q_spec.source_name,
                            "discovered_under_domain": q_spec.domain_name,
                            "discovery_query_strategy": q_spec.search_strategy,
                            "source_id": q_spec.source_id,
                        }
                    )
                q_spec.execution_status = "executed"
            except Exception as exc:
                q_spec.execution_status = "failed"
                logger.warning("Discovery query failed (%s): %s", q_spec.query, exc)
            return q_spec, res_list

        ran_total = 0
        time_exceeded = False
        mini_batch_size = max(1, min(3, ctx.budget.max_concurrent_tasks))
        while ran_total < max_to_run:
            if (time.monotonic() - disc_t0) >= ctx.budget.discovery_max_time_sec:
                time_exceeded = True
                break
            step_size = min(mini_batch_size, max_to_run - ran_total)
            batch = select_next_adaptive_batch(
                pool,
                batch_size=step_size,
                domain_counts=q_by_dom,
                source_counts=source_counts,
                strategy_counts=strategy_counts,
                category_counts=category_counts,
                source_yields=source_yields,
                per_provider_cap=ctx.budget.per_provider_query_cap,
            )
            if not batch:
                break
            with ThreadPoolExecutor(max_workers=len(batch)) as executor:
                futures = [executor.submit(_run_query, qi) for qi in batch]
                for fut in as_completed(futures):
                    q_spec, recs = fut.result()
                    ran_total += 1
                    executed_queries.append(q_spec.query)
                    spec_dump = q_spec.model_dump()
                    spec_dump["result_count"] = len(recs)
                    executed_specs.append(spec_dump)

                    dname = q_spec.domain_name or "General"
                    q_by_dom[dname] = q_by_dom.get(dname, 0) + 1
                    r_by_dom[dname] = r_by_dom.get(dname, 0) + len(recs)
                    source_counts[q_spec.source_id] = source_counts.get(q_spec.source_id, 0) + 1
                    strategy_counts[q_spec.search_strategy] = strategy_counts.get(q_spec.search_strategy, 0) + 1
                    source_yields[q_spec.source_id] = 0.85 if recs else 0.15
                    for cat in q_spec.expected_record_categories:
                        category_counts[cat] = category_counts.get(cat, 0) + len(recs)
                    raw_records.extend(recs)
            if len(raw_records) >= target_batch * 3:
                break

        if not pool:
            stopping_reason = "All generated non-duplicate queries have been executed."
        elif time_exceeded:
            stopping_reason = f"Discovery wall-clock time limit reached ({ctx.budget.discovery_max_time_sec}s)."
        elif ran_total < len(pool):
            stopping_reason = (
                f"Discovery budget/provider cap reached ({ran_total}/{len(pool)} "
                f"queries executed; remaining_budget={max(0, ctx.budget.search_budget - ctx.search.search_calls)})."
            )
        else:
            stopping_reason = "All scheduled discovery queries completed."

        return {
            "raw_records": raw_records,
            "executed_queries": executed_queries,
            "executed_query_specs": executed_specs,
            "queries_by_domain": q_by_dom,
            "results_by_domain": r_by_dom,
            "discovery_stopping_reason": stopping_reason,
            "search_provider_metrics": ctx.search.orchestrator.get_metrics_summary(),
            "current_stage": "collect_problem_statements",
        }

    def normalize_records(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        ctx.repo.update_run_status(run_id, ResearchStatus.DISCOVERING, "normalize_records")
        plan_dict = state.get("theme_plan_dict")
        plan = ThemeDiscoveryPlan.model_validate(plan_dict) if plan_dict else None

        normalized_problems: list[dict[str, Any]] = []
        comp_statements: list[dict[str, Any]] = []
        opportunities: list[dict[str, Any]] = []
        research_evidence: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        review_queue: list[dict[str, Any]] = []
        stage_b_extractor = ContentExtractor(settings=ctx.settings.model_copy(update={"tavily_api_key": ""}))
        stage_b_fetches = 0

        for raw in state.get("raw_records", []):
            raw_title = sanitize_untrusted_text(raw.get("title", ""), max_chars=220)
            raw_desc = sanitize_untrusted_text(raw.get("description", ""), max_chars=2000)
            url = str(raw.get("source_url", "")).strip()
            norm_url = normalize_url(url) or url
            desc = clean_content_text(raw_desc)
            title = clean_title(raw_title, desc, norm_url)
            if not title or not url:
                continue
            noise_reason = check_deterministic_noise(norm_url, raw_title, raw_desc, desc)
            if noise_reason:
                rejected.append(
                    {
                        "title": title,
                        "source_url": norm_url,
                        "competition": str(raw.get("competition", "Indian Hackathon")).strip(),
                        "theme_relevance_score": 0.0,
                        "confidence": 0.92,
                        "is_official_source": False,
                        "discovered_under_domain": str(raw.get("discovered_under_domain", "")),
                        "reason": f"Deterministically rejected: {noise_reason}.",
                    }
                )
                continue
            comp = str(raw.get("competition", "Indian Hackathon")).strip()
            organizer = str(raw.get("organizer", "Unknown Organizer"))
            under_dom = str(raw.get("discovered_under_domain", ""))
            strategy = str(raw.get("discovery_query_strategy", ""))
            dedup_key = _normalize_dedup_key(title, comp)

            classified, rel, auth, reason = classify_discovery_record(
                run_id=run_id,
                title=title,
                description=desc or title,
                source_url=url,
                organizer=organizer,
                competition=comp,
                publication_date=raw.get("publication_date"),
                plan=plan,
                discovered_under_domain=under_dom,
                discovery_query_strategy=strategy,
                deduplication_key=dedup_key,
            )

            # Stage B full-content verification for provisional opportunity candidates
            if (
                not isinstance(classified, (CompetitionProblemStatement, RealWorldProblemOpportunity))
                and stage_b_fetches < 6
                and is_provisional_opportunity_candidate(title, desc, url, rel)
            ):
                stage_b_fetches += 1
                outcome = stage_b_extractor.extract_with_metadata(url, max_chars=2500)
                if outcome.success and len(outcome.text.strip()) >= 80:
                    classified_b, rel_b, auth_b, reason_b = classify_discovery_record(
                        run_id=run_id,
                        title=title,
                        description=desc or title,
                        source_url=url,
                        organizer=organizer,
                        competition=comp,
                        publication_date=raw.get("publication_date"),
                        plan=plan,
                        discovered_under_domain=under_dom,
                        discovery_query_strategy=strategy,
                        extracted_text=outcome.text,
                        deduplication_key=dedup_key,
                    )
                    if isinstance(classified_b, RealWorldProblemOpportunity):
                        classified_b.full_content_verified = True
                        classified_b.provisional_verification_status = "verified_full_content"
                        classified, rel, auth, reason = classified_b, rel_b, auth_b, reason_b
                    else:
                        review_queue.append(
                            {
                                "title": title,
                                "source_url": url,
                                "status": "stage_b_not_promoted",
                                "reason": reason_b,
                            }
                        )
                else:
                    review_queue.append(
                        {
                            "title": title,
                            "source_url": url,
                            "status": "stage_b_retrieval_failed",
                            "reason": outcome.error or "Full content retrieval failed; retained for human review.",
                        }
                    )

            if classified is None:
                rejected.append(
                    {
                        "title": title,
                        "source_url": url,
                        "competition": comp,
                        "theme_relevance_score": rel.theme_relevance_score,
                        "confidence": rel.confidence,
                        "is_official_source": auth.is_official_source,
                        "discovered_under_domain": under_dom,
                        "reason": reason,
                    }
                )
                normalized_problems.append(
                    ProblemStatement(
                        run_id=run_id,
                        title=title,
                        description=desc or title,
                        organizer=organizer,
                        competition=comp,
                        theme=str(raw.get("theme", "General")),
                        source_url=url,
                        is_official_source=auth.is_official_source,
                        publication_date=raw.get("publication_date"),
                        verification_status=auth.verification_status,
                        deduplication_key=dedup_key,
                        screening_passed=False,
                        screening_notes=reason,
                        theme_relevance_score=rel.theme_relevance_score,
                        matched_domains=rel.matched_domains,
                        discovered_under_domain=under_dom,
                        discovery_query_strategy=strategy,
                        record_category="rejected",
                    ).model_dump()
                )
                continue

            if isinstance(classified, SupportingResearchEvidence):
                research_evidence.append(classified.model_dump())
                continue

            if isinstance(classified, CompetitionProblemStatement):
                comp_statements.append(classified.model_dump())
                needs_hr = classified.competition_verification_status == "requires_human_review"
                if needs_hr:
                    review_queue.append(
                        {
                            "title": classified.title,
                            "source_url": classified.original_source_url,
                            "status": "competition_requires_human_review",
                            "reason": f"Insufficient competition evidence (problem_quality={classified.problem_quality}).",
                        }
                    )
                prob = ProblemStatement(
                    problem_id=classified.problem_id,
                    run_id=run_id,
                    title=classified.title,
                    description=classified.description,
                    organizer=classified.organizer,
                    competition=classified.competition_name,
                    theme=str(raw.get("theme", "General")),
                    source_url=classified.original_source_url,
                    is_official_source=auth.is_official_source,
                    publication_date=classified.publication_date,
                    verification_status=classified.verification_status,
                    deduplication_key=dedup_key,
                    screening_passed=not needs_hr,
                    screening_notes=classified.relevance_explanation,
                    theme_relevance_score=classified.theme_relevance_score,
                    matched_domains=classified.matched_domains,
                    discovered_under_domain=under_dom,
                    discovery_query_strategy=strategy,
                    record_category="competition_problem_statement",
                )
                normalized_problems.append(prob.model_dump())
            elif isinstance(classified, RealWorldProblemOpportunity):
                opportunities.append(classified.model_dump())
                prob = ProblemStatement(
                    problem_id=classified.opportunity_id,
                    run_id=run_id,
                    title=classified.title,
                    description=classified.problem_description,
                    organizer=organizer,
                    competition="Real-World Opportunity",
                    theme=str(raw.get("theme", "General")),
                    source_url=classified.original_source_url,
                    is_official_source=auth.is_official_source,
                    publication_date=raw.get("publication_date"),
                    verification_status=auth.verification_status,
                    deduplication_key=dedup_key,
                    screening_passed=True,
                    screening_notes=classified.relevance_explanation,
                    theme_relevance_score=classified.theme_relevance_score,
                    matched_domains=classified.matched_domains,
                    discovered_under_domain=under_dom,
                    discovery_query_strategy=strategy,
                    record_category="real_world_opportunity",
                )
                normalized_problems.append(prob.model_dump())

        return {
            "problems": normalized_problems,
            "competition_problem_statements": comp_statements,
            "real_world_opportunities": opportunities,
            "supporting_research_evidence": research_evidence,
            "rejected_candidates": rejected,
            "classification_review_queue": review_queue,
            "current_stage": "normalize_records",
        }

    def deduplicate_records(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        target_batch = min(50, max(1, int(state.get("requested_batch_size", 50))))
        seen_url_hash: set[tuple[str, str]] = set()
        deduped: list[ProblemStatement] = []
        strict_dupes = 0

        for p_dict in state.get("problems", []):
            p = ProblemStatement.model_validate(p_dict)
            norm_url = normalize_url(p.source_url) or p.source_url
            content_hash = compute_content_hash(clean_content_text(p.description))
            key = (norm_url, content_hash)
            if key in seen_url_hash:
                strict_dupes += 1
                continue
            seen_url_hash.add(key)
            p.source_url = norm_url
            deduped.append(p)

        deduped = deduped[:target_batch]
        ctx.repo.save_problems(deduped)

        dedup_cps, rem_cps = deduplicate_semantic_records(
            state.get("competition_problem_statements", []),
            url_field="original_source_url",
            text_fields=("title", "description"),
        )
        dedup_opp, rem_opp = deduplicate_semantic_records(
            state.get("real_world_opportunities", []),
            url_field="original_source_url",
            text_fields=("title", "problem_description"),
        )
        dedup_ev, rem_ev = deduplicate_semantic_records(
            state.get("supporting_research_evidence", []),
            url_field="source_url",
            text_fields=("title", "extracted_findings"),
        )

        return {
            "problems": [p.model_dump() for p in deduped],
            "competition_problem_statements": dedup_cps,
            "real_world_opportunities": dedup_opp,
            "supporting_research_evidence": dedup_ev,
            "duplicates_removed_count": rem_cps + rem_opp + rem_ev,
            "current_stage": "deduplicate_records",
        }

    def screen_candidates(state: HackLensState) -> dict[str, Any]:
        run_id = state["run_id"]
        plan_dict = state.get("theme_plan_dict")
        plan = ThemeDiscoveryPlan.model_validate(plan_dict) if plan_dict else None
        target_batch = min(50, max(1, int(state.get("requested_batch_size", 50))))

        screened: list[ProblemStatement] = []
        passed_count = 0
        for p_dict in state.get("problems", []):
            p = ProblemStatement.model_validate(p_dict)
            if p.record_category == "rejected":
                p.screening_passed = False
            elif len(p.title.strip()) < 8 or len(p.description.strip()) < 20:
                p.screening_passed = False
                p.screening_notes = "Insufficient problem description for deep investigation."
            elif plan is not None and p.theme_relevance_score < 0.12:
                p.screening_passed = False
                p.screening_notes = (
                    f"Rejected: off-theme (relevance {p.theme_relevance_score:.2f} < 0.12)."
                )
            else:
                p.screening_passed = True
                if not p.screening_notes:
                    p.screening_notes = "Passed initial quality, provenance, and theme-relevance screen."
                passed_count += 1
            screened.append(p)
        ctx.repo.save_problems(screened)

        # Link supporting research evidence to competition problem statements and opportunities
        cps_objs = [
            CompetitionProblemStatement.model_validate(d)
            for d in state.get("competition_problem_statements", [])
        ]
        opp_objs = [
            RealWorldProblemOpportunity.model_validate(d)
            for d in state.get("real_world_opportunities", [])
        ]
        ev_objs = [
            SupportingResearchEvidence.model_validate(d)
            for d in state.get("supporting_research_evidence", [])
        ]
        link_research_evidence(cps_objs, opp_objs, ev_objs)

        if hasattr(ctx.repo, "save_discovery_records"):
            ctx.repo.save_discovery_records(
                run_id=run_id,
                competition_problems=cps_objs,
                opportunities=opp_objs,
                supporting_evidence=ev_objs,
            )
            cps_objs = ctx.repo.list_competition_problem_statements(run_id)
            opp_objs = ctx.repo.list_real_world_opportunities(run_id)
            ev_objs = ctx.repo.list_supporting_research_evidence(run_id)

        research_by_domain: dict[str, int] = {}
        for ev in ev_objs:
            for dname in ev.related_domains:
                research_by_domain[dname] = research_by_domain.get(dname, 0) + 1

        needs_disc_replan = False
        updated_plan_dict = plan_dict
        direct_cov: dict[str, float] = {}
        cross_cov: dict[str, float] = {}
        cov_list: list[dict[str, Any]] = []
        if plan is not None:
            remaining_search = max(0, ctx.budget.search_budget - ctx.search.search_calls)
            stats, uncovered = ctx.theme_engine.compute_coverage_and_replan(
                plan=plan,
                problems=screened,
                queries_by_domain=state.get("queries_by_domain", {}),
                results_by_domain=state.get("results_by_domain", {}),
                remaining_search_budget=remaining_search,
                research_by_domain=research_by_domain,
            )
            ctx.repo.save_theme_plan(plan)
            updated_plan_dict = plan.model_dump()
            cov_list = [s.model_dump() for s in stats]
            direct_cov = {s.domain_name: s.direct_coverage_ratio for s in stats}
            cross_cov = {s.domain_name: s.cross_domain_ratio for s in stats}
            disc_cycle = state.get("discovery_replan_cycle", 0)
            if passed_count < target_batch and uncovered and disc_cycle < 1 and remaining_search > 0:
                needs_disc_replan = True

        from hacklens.tools.source_registry import DISCOVERY_STRATEGIES

        quality_metrics = compute_discovery_quality_metrics(
            raw_count=len(state.get("raw_records", [])),
            duplicates_removed=int(state.get("duplicates_removed_count", 0)),
            cps_list=cps_objs,
            opp_list=opp_objs,
            ev_list=ev_objs,
            executed_query_specs=state.get("executed_query_specs", []),
            all_domains=[d.name for d in plan.domains] if plan is not None else [],
            all_strategies=DISCOVERY_STRATEGIES,
            review_queue=state.get("classification_review_queue", []),
        )

        return {
            "problems": [p.model_dump() for p in screened],
            "competition_problem_statements": [c.model_dump() for c in cps_objs],
            "real_world_opportunities": [o.model_dump() for o in opp_objs],
            "supporting_research_evidence": [e.model_dump() for e in ev_objs],
            "theme_plan_dict": updated_plan_dict,
            "domain_search_coverage": cov_list,
            "direct_domain_coverage": direct_cov,
            "cross_domain_coverage": cross_cov,
            "search_provider_metrics": ctx.search.orchestrator.get_metrics_summary(),
            "discovery_quality_metrics": quality_metrics,
            "needs_discovery_replan": needs_disc_replan,
            "current_stage": "screen_candidates",
        }

    def replan_discovery(state: HackLensState) -> dict[str, Any]:
        next_cycle = state.get("discovery_replan_cycle", 0) + 1
        plan = ThemeDiscoveryPlan.model_validate(state["theme_plan_dict"])
        uncovered_domains = [
            d for d in plan.domains
            if not d.deprioritized
            and any(
                s.domain_name == d.name and s.status in ("uncovered", "unsearched")
                for s in plan.coverage_stats
            )
        ]
        existing_queries = {q.strip().lower() for q in state.get("executed_queries", [])}
        replan_queries: list[dict[str, Any]] = []
        for dom in uncovered_domains[:3]:
            alt = ctx.theme_engine.generate_alternative_domain_queries(
                domain=dom,
                theme=plan.interpretation.theme,
                existing_queries=existing_queries,
            )
            replan_queries.extend(alt[:2])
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

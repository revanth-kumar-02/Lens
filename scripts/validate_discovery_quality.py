"""Live Discovery Intelligence V4 validation on RCAI 2027 (Digital privacy-aware AI solutions)."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hacklens.config import ExecutionBudget, get_settings
from hacklens.graph.nodes import GraphRuntimeContext, make_nodes
from hacklens.models.domain import ResearchRun, ThemeDiscoveryPlan
from hacklens.persistence.database import HackLensRepository
from hacklens.tools.source_registry import HACKATHON_SOURCES

COMPETITION = "RCAI 2027"
SELECTED_THEME = "Digital privacy-aware AI solutions."


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--budget", type=int, default=30, help="Total search query budget for this run")
    parser.add_argument("--discovery-cap", type=int, default=30, help="Max discovery queries")
    parser.add_argument("--per-provider-cap", type=int, default=6, help="Max queries per source provider")
    args = parser.parse_args()

    t_start = time.perf_counter()
    settings = get_settings()
    budget = ExecutionBudget(
        search_budget=args.budget,
        discovery_max_queries=args.discovery_cap,
        per_provider_query_cap=args.per_provider_cap,
        discovery_max_time_sec=120.0,
        llm_call_budget=20,
        max_concurrent_tasks=3,
        max_replan_cycles=1,
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "validation_v4.db")
        repo = HackLensRepository(db_path=db_path)
        ctx = GraphRuntimeContext(repo=repo, settings=settings, budget=budget)
        nodes = make_nodes(ctx)

        run = ResearchRun(
            query=f"{COMPETITION} - {SELECTED_THEME}",
            hackathon_theme=SELECTED_THEME,
            selected_theme=SELECTED_THEME,
            competition_profile="general_india",
            selected_sources=list(HACKATHON_SOURCES.keys()),
            requested_batch_size=50,
        )
        repo.save_run(run)

        state: dict[str, Any] = {
            "run_id": run.run_id,
            "query": run.query,
            "hackathon_theme": SELECTED_THEME,
            "selected_theme": SELECTED_THEME,
            "hackathon_description": "RCAI 2027 24-Hour AI Hackathon at NIT Calicut.",
            "official_guidelines": "",
            "competition_profile": "general_india",
            "selected_sources": list(HACKATHON_SOURCES.keys()),
            "requested_batch_size": 50,
            "raw_records": [],
            "executed_queries": [],
            "executed_query_specs": [],
            "problems": [],
            "queries_by_domain": {},
            "results_by_domain": {},
            "discovery_replan_cycle": 0,
            "needs_discovery_replan": False,
        }

        for step_name in (
            "initialize_run",
            "interpret_theme",
            "discover_sources",
            "collect_problem_statements",
            "normalize_records",
            "deduplicate_records",
            "screen_candidates",
        ):
            state.update(nodes[step_name](state))

        total_queries_generated = len(state.get("discovered_queries", []))

        if state.get("needs_discovery_replan", False):
            state.update(nodes["replan_discovery"](state))
            total_queries_generated += len(state.get("discovered_queries", []))
            for step_name in (
                "collect_problem_statements",
                "normalize_records",
                "deduplicate_records",
                "screen_candidates",
            ):
                state.update(nodes[step_name](state))

        db_rows_before = len(repo.list_discovery_records(run.run_id))

        # Reprocess identical raw batch to verify DB idempotency
        for step_name in ("normalize_records", "deduplicate_records", "screen_candidates"):
            state.update(nodes[step_name](state))

        db_rows_after = len(repo.list_discovery_records(run.run_id))
        cps_list = repo.list_competition_problem_statements(run.run_id)
        opp_list = repo.list_real_world_opportunities(run.run_id)
        ev_list = repo.list_supporting_research_evidence(run.run_id)

        all_ids = [c.problem_id for c in cps_list] + [o.opportunity_id for o in opp_list] + [e.evidence_id for e in ev_list]
        duplicate_ids = len(all_ids) - len(set(all_ids))
        rejected = state.get("rejected_candidates", [])
        orch_metrics = state.get("search_provider_metrics") or ctx.search.orchestrator.get_metrics_summary()

        report = {
            "elapsed_sec": round(time.perf_counter() - t_start, 2),
            "budget_config": {"search_budget": args.budget, "discovery_cap": args.discovery_cap, "per_provider_cap": args.per_provider_cap},
            "stopping_reason": state.get("discovery_stopping_reason", ""),
            "idempotency_audit": {
                "db_rows_before_reprocessing": db_rows_before,
                "db_rows_after_reprocessing": db_rows_after,
                "duplicate_ids": duplicate_ids,
            },
            "metrics": {
                "total_queries_generated": total_queries_generated,
                "queries_executed": len(state.get("executed_queries", [])),
                "raw_search_results": len(state.get("raw_records", [])),
                "duplicates_removed": state.get("duplicates_removed_count", 0),
                "competition_problem_statements": len(cps_list),
                "verified_competition_problem_statements": sum(1 for c in cps_list if c.verified_problem_statement),
                "real_world_opportunities": len(opp_list),
                "supporting_research_evidence": len(ev_list),
                "rejected_candidates": len(rejected),
                "classification_review_queue": len(state.get("classification_review_queue", [])),
            },
            "discovery_quality_metrics": state.get("discovery_quality_metrics", {}),
            "provider_metrics": orch_metrics,
            "all_competition_problem_statements": [
                {
                    "title": c.title,
                    "competition_name": c.competition_name,
                    "publication_tier": c.publication_tier,
                    "competition_verification_status": c.competition_verification_status,
                    "problem_quality": c.problem_quality,
                    "competition_year": c.competition_year,
                    "verified": c.verified_problem_statement,
                    "url": c.original_source_url,
                    "relevance": c.theme_relevance_score,
                    "authenticity": c.source_authenticity.authenticity_score,
                }
                for c in cps_list
            ],
            "all_real_world_opportunities": [
                {
                    "title": o.title,
                    "url": o.original_source_url,
                    "stakeholders": o.affected_stakeholders,
                    "full_content_verified": o.full_content_verified,
                    "relevance": o.theme_relevance_score,
                }
                for o in opp_list
            ],
        }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

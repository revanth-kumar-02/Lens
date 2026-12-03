"""Live Discovery Intelligence V2 validation on RCAI 2027 (Digital privacy-aware AI solutions)."""

from __future__ import annotations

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
    t_start = time.perf_counter()
    settings = get_settings()
    budget = ExecutionBudget(
        search_budget=20,
        llm_call_budget=15,
        max_concurrent_tasks=2,
        max_replan_cycles=1,
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "validation_v2.db")
        repo = HackLensRepository(db_path=db_path)
        ctx = GraphRuntimeContext(repo=repo, settings=settings, budget=budget)
        nodes = make_nodes(ctx)

        run = ResearchRun(
            query=f"{COMPETITION} - {SELECTED_THEME}",
            hackathon_theme=SELECTED_THEME,
            selected_theme=SELECTED_THEME,
            competition_profile="general_india",
            selected_sources=list(HACKATHON_SOURCES.keys()),
            requested_batch_size=30,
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
            "requested_batch_size": 30,
            "raw_records": [],
            "executed_queries": [],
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

        # Verify native DB persistence of all 3 categories
        cps_list = repo.list_competition_problem_statements(run.run_id)
        opp_list = repo.list_real_world_opportunities(run.run_id)
        ev_list = repo.list_supporting_research_evidence(run.run_id)
        rejected = state.get("rejected_candidates", [])
        plan = ThemeDiscoveryPlan.model_validate(state["theme_plan_dict"])
        orch_metrics = state.get("search_provider_metrics") or ctx.search.orchestrator.get_metrics_summary()

        report = {
            "elapsed_sec": round(time.perf_counter() - t_start, 2),
            "competition": COMPETITION,
            "selected_theme": SELECTED_THEME,
            "stopping_reason": state.get("discovery_stopping_reason", ""),
            "metrics": {
                "total_queries_generated": total_queries_generated,
                "queries_executed": len(state.get("executed_queries", [])),
                "raw_search_results": len(state.get("raw_records", [])),
                "competition_problem_statements": len(cps_list),
                "real_world_opportunities": len(opp_list),
                "supporting_research_evidence": len(ev_list),
                "rejected_candidates": len(rejected),
                "linked_evidence_edges": sum(len(e.related_problem_ids) for e in ev_list),
            },
            "domain_search_coverage": state.get("domain_search_coverage", []),
            "direct_domain_coverage": state.get("direct_domain_coverage", {}),
            "cross_domain_coverage": state.get("cross_domain_coverage", {}),
            "provider_metrics": orch_metrics,
            "sample_competition_problem_statements": [
                {
                    "title": c.title,
                    "url": c.original_source_url,
                    "authenticity": c.source_authenticity.authenticity_score,
                    "relevance": c.theme_relevance_score,
                    "confidence": c.confidence,
                    "linked_evidence": len(c.supporting_evidence),
                }
                for c in cps_list[:5]
            ],
            "sample_real_world_opportunities": [
                {
                    "title": o.title,
                    "url": o.original_source_url,
                    "stakeholders": o.affected_stakeholders,
                    "relevance": o.theme_relevance_score,
                    "confidence": o.confidence,
                    "linked_evidence": len(o.evidence),
                }
                for o in opp_list[:5]
            ],
            "sample_supporting_research": [
                {
                    "title": e.title,
                    "source_type": e.source_type.value,
                    "url": e.source_url,
                    "relevance": e.relevance_score,
                    "linked_targets": len(e.related_problem_ids),
                }
                for e in ev_list[:5]
            ],
        }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()

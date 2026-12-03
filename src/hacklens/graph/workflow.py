"""LangGraph StateGraph wiring with Send() fan-out, conditional replanning, and SQLite checkpointer."""

from __future__ import annotations

from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from hacklens.graph.nodes import GraphRuntimeContext, make_nodes
from hacklens.graph.state import HackLensState


def build_hacklens_graph(
    ctx: GraphRuntimeContext,
    checkpointer=None,
    interrupt_before_replan: bool = False,
):
    """Build and compile the 17-node HackLens AI orchestration graph."""
    nodes = make_nodes(ctx)
    builder = StateGraph(HackLensState)

    for name, fn in nodes.items():
        builder.add_node(name, fn)

    # Discovery & Screening Pipeline (FR-00 Theme Intelligence -> Discovery -> Screening)
    builder.add_edge(START, "initialize_run")
    builder.add_edge("initialize_run", "interpret_theme")
    builder.add_edge("interpret_theme", "discover_sources")
    builder.add_edge("discover_sources", "collect_problem_statements")
    builder.add_edge("collect_problem_statements", "normalize_records")
    builder.add_edge("normalize_records", "deduplicate_records")
    builder.add_edge("deduplicate_records", "screen_candidates")

    def route_after_screening(state: HackLensState) -> Literal["replan_discovery", "create_investigation_plan"]:
        if state.get("needs_discovery_replan", False):
            return "replan_discovery"
        return "create_investigation_plan"

    builder.add_conditional_edges(
        "screen_candidates",
        route_after_screening,
        {
            "replan_discovery": "replan_discovery",
            "create_investigation_plan": "create_investigation_plan",
        },
    )
    builder.add_edge("replan_discovery", "collect_problem_statements")
    builder.add_edge("create_investigation_plan", "dispatch_dynamic_tasks")

    # Runtime Send() fan-out for parallel dynamic agent execution
    def route_dynamic_tasks(state: HackLensState) -> list[Send] | str:
        pending = state.get("pending_tasks", [])
        if not pending:
            return "aggregate_evidence"
        problems_map = {p["problem_id"]: p for p in state.get("problems", [])}
        sends: list[Send] = []
        for t in pending:
            prob = problems_map.get(t["problem_id"])
            if prob:
                sends.append(
                    Send(
                        "execute_investigation_task",
                        {
                            "run_id": state["run_id"],
                            "task_dict": t,
                            "problem_dict": prob,
                        },
                    )
                )
        return sends if sends else "aggregate_evidence"

    builder.add_conditional_edges(
        "dispatch_dynamic_tasks",
        route_dynamic_tasks,
        ["execute_investigation_task", "aggregate_evidence"],
    )
    builder.add_edge("execute_investigation_task", "aggregate_evidence")
    builder.add_edge("aggregate_evidence", "evaluate_evidence")

    # Conditional replanning loop
    def route_after_evidence(state: HackLensState) -> Literal["replan_investigation", "score_problem"]:
        if state.get("needs_replan", False):
            return "replan_investigation"
        return "score_problem"

    builder.add_conditional_edges(
        "evaluate_evidence",
        route_after_evidence,
        {
            "replan_investigation": "replan_investigation",
            "score_problem": "score_problem",
        },
    )
    builder.add_edge("replan_investigation", "dispatch_dynamic_tasks")

    # Evaluation & Final Ranking Pipeline
    builder.add_edge("score_problem", "validate_solution")
    builder.add_edge("validate_solution", "assess_team_feasibility")
    builder.add_edge("assess_team_feasibility", "rank_candidates")
    builder.add_edge("rank_candidates", "generate_final_report")
    builder.add_edge("generate_final_report", END)

    interrupts = ["replan_investigation"] if interrupt_before_replan else None
    return builder.compile(checkpointer=checkpointer, interrupt_before=interrupts)

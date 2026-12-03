"""Dedicated LangGraph workflow for Section 11 Solution Blueprint generation & HITL approval."""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from hacklens.agents.blueprint_generator import BlueprintGenerator
from hacklens.config import ExecutionBudget, Settings
from hacklens.evaluation.team_assessor import assess_team_feasibility
from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import (
    Evidence,
    ProblemStatement,
    SolutionBlueprint,
    SolutionProposal,
    TeamProfile,
)
from hacklens.persistence.database import HackLensRepository
from hacklens.tools.search import SearchService


class BlueprintState(TypedDict, total=False):
    problem_id: str
    team_id: str
    problem_dict: dict[str, Any]
    team_dict: dict[str, Any]
    evidence_dicts: list[dict[str, Any]]
    blueprint_dict: dict[str, Any]
    team_feasibility_score: float
    quality_review_notes: list[str]
    approved: bool
    current_stage: str


def build_blueprint_graph(
    repo: HackLensRepository,
    settings: Settings,
    budget: ExecutionBudget | None = None,
    checkpointer=None,
    interrupt_for_approval: bool = False,
):
    """Build a dedicated, checkpointed LangGraph workflow for Solution Blueprints."""
    budget = budget or ExecutionBudget()
    llm = BudgetedGroqClient(settings=settings, budget=budget)
    search = SearchService(settings=settings, budget=budget)
    generator = BlueprintGenerator(llm_client=llm, search_service=search)

    def analyze_and_synthesize(state: BlueprintState) -> dict[str, Any]:
        prob = ProblemStatement.model_validate(state["problem_dict"])
        team = TeamProfile.model_validate(state["team_dict"])
        evidence = [Evidence.model_validate(e) for e in state.get("evidence_dicts", [])]
        bp = generator.generate(problem=prob, evidence_items=evidence, team=team)
        return {
            "blueprint_dict": bp.model_dump(),
            "current_stage": "analyze_and_synthesize",
        }

    def review_feasibility_and_quality(state: BlueprintState) -> dict[str, Any]:
        prob = ProblemStatement.model_validate(state["problem_dict"])
        team = TeamProfile.model_validate(state["team_dict"])
        bp = SolutionBlueprint.model_validate(state["blueprint_dict"])

        # Cross-check proposed stack against TeamProfile using team_assessor
        proposal = SolutionProposal(
            problem_id=prob.problem_id,
            title=bp.proposed_solution.recommended_solution[:100],
            summary=bp.proposed_solution.how_it_works,
            architecture_notes=bp.system_architecture.data_flow,
            tech_stack=[t.technology for t in bp.technology_stack],
        )
        team_score, _, team_risks = assess_team_feasibility(prob, team, solution=proposal)
        notes = [f"Team feasibility score for blueprint stack: {team_score:.1f}/100"]
        notes.extend(team_risks)
        if len(bp.implementation_roadmap) < 8:
            notes.append("Roadmap has fewer than 8 standard phases.")
        return {
            "team_feasibility_score": team_score,
            "quality_review_notes": notes,
            "current_stage": "review_feasibility_and_quality",
        }

    def approve_blueprint(state: BlueprintState) -> dict[str, Any]:
        return {
            "approved": True,
            "current_stage": "approve_blueprint",
        }

    def finalize_blueprint(state: BlueprintState) -> dict[str, Any]:
        bp = SolutionBlueprint.model_validate(state["blueprint_dict"])
        repo.save_blueprint(bp)
        return {
            "blueprint_dict": bp.model_dump(),
            "current_stage": "finalize_blueprint",
        }

    builder = StateGraph(BlueprintState)
    builder.add_node("analyze_and_synthesize", analyze_and_synthesize)
    builder.add_node("review_feasibility_and_quality", review_feasibility_and_quality)
    builder.add_node("approve_blueprint", approve_blueprint)
    builder.add_node("finalize_blueprint", finalize_blueprint)

    builder.add_edge(START, "analyze_and_synthesize")
    builder.add_edge("analyze_and_synthesize", "review_feasibility_and_quality")
    builder.add_edge("review_feasibility_and_quality", "approve_blueprint")
    builder.add_edge("approve_blueprint", "finalize_blueprint")
    builder.add_edge("finalize_blueprint", END)

    interrupts = ["approve_blueprint"] if interrupt_for_approval else None
    return builder.compile(checkpointer=checkpointer, interrupt_before=interrupts)

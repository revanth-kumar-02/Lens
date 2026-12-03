"""LangGraph state schema with reducers for parallel dynamic agent execution."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


def _merge_dicts(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = dict(left or {})
    merged.update(right or {})
    return merged


class HackLensState(TypedDict, total=False):
    run_id: str
    query: str
    hackathon_theme: str
    hackathon_description: str
    official_guidelines: str
    requested_batch_size: int
    competition_profile: str
    selected_sources: list[str]
    team_id: str | None
    generate_hypotheses: bool
    user_solutions: dict[str, list[dict[str, Any]]]

    # FR-00 Theme Intelligence, Resolution & Discovery Replanning
    conversation_messages: list[dict[str, Any]]
    original_user_input: str
    uploaded_document_content: dict[str, Any]
    extracted_theme_options: list[str]
    selected_theme: str
    theme_resolution: dict[str, Any]
    domain_analysis: list[dict[str, Any]]
    domain_validation: dict[str, Any]
    search_strategy: str
    theme_plan_dict: dict[str, Any]
    discovery_replan_cycle: int
    needs_discovery_replan: bool
    queries_by_domain: dict[str, int]
    results_by_domain: dict[str, int]

    # Discovery & normalization (V1 compatible + V2 separated collections)
    discovered_queries: list[dict[str, Any]]
    executed_queries: list[str]
    executed_query_specs: list[dict[str, Any]]
    raw_records: list[dict[str, Any]]
    problems: list[dict[str, Any]]
    competition_problem_statements: list[dict[str, Any]]
    real_world_opportunities: list[dict[str, Any]]
    supporting_research_evidence: list[dict[str, Any]]
    rejected_candidates: list[dict[str, Any]]
    classification_review_queue: list[dict[str, Any]]
    domain_search_coverage: list[dict[str, Any]]
    direct_domain_coverage: dict[str, float]
    cross_domain_coverage: dict[str, float]
    search_provider_metrics: dict[str, Any]
    discovery_quality_metrics: dict[str, Any]
    discovery_stopping_reason: str
    duplicates_removed_count: int

    # Dynamic orchestration & parallel map-reduce
    pending_tasks: list[dict[str, Any]]
    completed_tasks: Annotated[list[dict[str, Any]], operator.add]
    collected_evidence: Annotated[list[dict[str, Any]], operator.add]

    # Evidence evaluation & replanning
    evidence_assessments: dict[str, dict[str, Any]]
    evidence_gaps_by_problem: dict[str, list[str]]
    needs_replan: bool
    replan_cycle: int
    replan_events: Annotated[list[dict[str, Any]], operator.add]

    # Scoring & final ranking
    problem_scores: dict[str, dict[str, Any]]
    solution_validations: dict[str, dict[str, Any]]
    team_assessments: dict[str, dict[str, Any]]
    evaluations: list[dict[str, Any]]
    final_report_markdown: str

    # Runtime tracking
    current_stage: str
    errors: Annotated[list[str], operator.add]
    budget_dict: dict[str, Any]
    metrics_dict: dict[str, Any]
    pause_for_approval: bool


class TaskWorkerInput(TypedDict):
    """Payload sent via LangGraph Send() to execute_investigation_task."""

    run_id: str
    task_dict: dict[str, Any]
    problem_dict: dict[str, Any]

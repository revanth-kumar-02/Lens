"""Tests for DynamicAgentFactory and InvestigationPlanner."""

import pytest

from hacklens.agents.factory import AgentBudgetExceededError, DynamicAgentFactory
from hacklens.agents.planner import InvestigationPlanner
from hacklens.config import ExecutionBudget
from hacklens.models.domain import ProblemStatement


def test_dynamic_planner_and_budget_enforcement() -> None:
    budget = ExecutionBudget(max_agent_instances=5)
    factory = DynamicAgentFactory(budget=budget)
    planner = InvestigationPlanner(factory=factory, llm_client=None)

    prob = ProblemStatement(
        run_id="run_1",
        title="AI-powered agricultural disease detection for smallholders",
        description="Use mobile vision models to detect crop blight in rural India.",
        source_url="https://sih.gov.in/ps/1",
    )

    tasks = planner.plan_initial_tasks("run_1", prob, max_tasks_per_problem=4)
    assert len(tasks) == 4
    assert all(t.agent_spec.permitted_tools for t in tasks)

    # Replan for dataset gap (1 remaining slot in budget)
    replan_tasks = planner.plan_replan_tasks(
        run_id="run_1",
        problem=prob,
        evidence_gaps=["Regional dataset gap detected for Indian crops"],
        existing_evidence=[],
    )
    assert len(replan_tasks) == 1
    assert replan_tasks[0].is_replan is True

    # Next instantiation must hit budget ceiling
    with pytest.raises(AgentBudgetExceededError):
        factory.create_task(
            run_id="run_1",
            problem=prob,
            assigned_role="Extra Agent",
            objective="Extra",
            task_description="Extra",
            expected_output="Extra",
            required_dimensions=["significance"],
            requested_tools=["web_search"],
        )

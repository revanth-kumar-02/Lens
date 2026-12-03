"""Dynamic Agent Factory: instantiates bounded, task-specific agents."""

from __future__ import annotations

from hacklens.config import ExecutionBudget
from hacklens.models.domain import (
    AgentExecutionStatus,
    AgentTask,
    DynamicAgentSpec,
    ProblemStatement,
)
from hacklens.tools.registry import ToolRegistry


class AgentBudgetExceededError(RuntimeError):
    """Raised when max_agent_instances for a run is reached."""


class DynamicAgentFactory:
    """Instantiates DynamicAgentSpec and AgentTask with strict tool & budget bounds."""

    def __init__(self, budget: ExecutionBudget | None = None) -> None:
        self.budget = budget or ExecutionBudget()
        self.instantiated_count = 0

    def create_task(
        self,
        run_id: str,
        problem: ProblemStatement,
        assigned_role: str,
        objective: str,
        task_description: str,
        expected_output: str,
        required_dimensions: list[str],
        requested_tools: list[str],
        input_evidence: list[str] | None = None,
        priority: int = 2,
        max_iterations: int = 3,
        token_budget: int = 4000,
        is_replan: bool = False,
    ) -> AgentTask:
        if self.instantiated_count >= self.budget.max_agent_instances:
            raise AgentBudgetExceededError(
                f"Max agent instances ({self.budget.max_agent_instances}) reached."
            )

        # Enforce tool whitelist — agents cannot request unknown or unapproved tools
        sanitized_tools = [
            t for t in requested_tools if t in ToolRegistry.AVAILABLE_TOOL_NAMES
        ]
        if not sanitized_tools:
            sanitized_tools = ["web_search"]

        spec = DynamicAgentSpec(
            assigned_role=assigned_role.strip(),
            objective=objective.strip(),
            task_description=task_description.strip(),
            input_evidence=input_evidence or [],
            expected_output=expected_output.strip(),
            required_research_dimensions=required_dimensions,
            permitted_tools=sanitized_tools,
            priority=max(1, min(5, priority)),
            max_iterations=max(1, min(6, max_iterations)),
            token_budget=min(token_budget, self.budget.token_budget),
            execution_status=AgentExecutionStatus.PENDING,
        )
        self.instantiated_count += 1

        return AgentTask(
            run_id=run_id,
            problem_id=problem.problem_id,
            agent_spec=spec,
            role=spec.assigned_role,
            objective=spec.objective,
            tool_permissions=list(spec.permitted_tools),
            task_status=AgentExecutionStatus.PENDING,
            is_replan=is_replan,
        )

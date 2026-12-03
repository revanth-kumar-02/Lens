"""Dynamic Investigation Planner: generates task-specific agents and replan tasks."""

from __future__ import annotations

import logging
from pydantic import BaseModel, Field

from hacklens.agents.factory import AgentBudgetExceededError, DynamicAgentFactory
from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import AgentTask, Evidence, ProblemStatement

logger = logging.getLogger(__name__)


class _PlannedTaskItem(BaseModel):
    assigned_role: str
    objective: str
    task_description: str
    expected_output: str
    required_dimensions: list[str]
    requested_tools: list[str]
    priority: int = Field(default=2, ge=1, le=5)


class _PlanOutput(BaseModel):
    tasks: list[_PlannedTaskItem]


class InvestigationPlanner:
    """Generates dynamic, problem-tailored agent tasks and gap-driven replan tasks."""

    def __init__(
        self,
        factory: DynamicAgentFactory,
        llm_client: BudgetedGroqClient | None = None,
    ) -> None:
        self.factory = factory
        self.llm_client = llm_client

    def plan_initial_tasks(
        self,
        run_id: str,
        problem: ProblemStatement,
        max_tasks_per_problem: int = 4,
    ) -> list[AgentTask]:
        """Determine investigation dimensions and instantiate task-specific agents."""
        planned_items: list[_PlannedTaskItem] = []

        if self.llm_client and self.llm_client.is_configured:
            try:
                out = self.llm_client.invoke_structured(
                    _PlanOutput,
                    system_prompt=(
                        "You are HackLens AI's Dynamic Investigation Orchestrator. "
                        "Design a minimal, high-signal set of task-specific research agents tailored to "
                        "the problem statement. Available tools: web_search, academic_search, "
                        "github_search, patent_search, dataset_search, extract_page. "
                        "Dimensions must map to: significance, existing_solutions, research, feasibility_data."
                    ),
                    user_prompt=(
                        f"Problem Title: {problem.title}\n"
                        f"Competition: {problem.competition} | Theme: {problem.theme}\n"
                        f"Description: {problem.description[:1200]}\n\n"
                        f"Generate up to {max_tasks_per_problem} distinct, non-overlapping investigation tasks."
                    ),
                    fast=True,
                )
                planned_items = out.tasks[:max_tasks_per_problem]
            except Exception as exc:
                logger.warning("LLM planning fallback for %s: %s", problem.problem_id, exc)

        if not planned_items:
            planned_items = self._default_domain_tasks(problem)[:max_tasks_per_problem]

        tasks: list[AgentTask] = []
        for item in planned_items:
            try:
                tasks.append(
                    self.factory.create_task(
                        run_id=run_id,
                        problem=problem,
                        assigned_role=item.assigned_role,
                        objective=item.objective,
                        task_description=item.task_description,
                        expected_output=item.expected_output,
                        required_dimensions=item.required_dimensions,
                        requested_tools=item.requested_tools,
                        priority=item.priority,
                        is_replan=False,
                    )
                )
            except AgentBudgetExceededError:
                break
        return tasks

    def plan_replan_tasks(
        self,
        run_id: str,
        problem: ProblemStatement,
        evidence_gaps: list[str],
        existing_evidence: list[Evidence],
    ) -> list[AgentTask]:
        """Generate targeted follow-up agents for identified evidence gaps."""
        if not evidence_gaps:
            return []

        existing_ids = [e.evidence_id for e in existing_evidence[:8]]
        tasks: list[AgentTask] = []

        for gap in evidence_gaps[:2]:
            gap_lower = gap.lower()
            if "dataset" in gap_lower or "feasibility_data" in gap_lower:
                role = "Regional Dataset & Data Strategy Investigator"
                dims = ["feasibility_data"]
                tools = ["dataset_search", "web_search"]
                desc = f"Address evidence gap: {gap}. Search regional Indian/public datasets and fallback collection strategies."
            elif "existing_solutions" in gap_lower:
                role = "Prior-Art & Competitor Deep-Dive Investigator"
                dims = ["existing_solutions"]
                tools = ["github_search", "patent_search", "web_search"]
                desc = f"Address evidence gap: {gap}. Identify commercial products, GitHub repos, and prior hackathon projects."
            elif "research" in gap_lower:
                role = "Academic & Technical Literature Investigator"
                dims = ["research"]
                tools = ["academic_search", "web_search"]
                desc = f"Address evidence gap: {gap}. Find peer-reviewed benchmarks and technical methods."
            else:
                role = "Significance & Gap Verification Investigator"
                dims = ["significance"]
                tools = ["web_search", "extract_page"]
                desc = f"Address evidence gap: {gap}. Verify real-world impact and resolve conflicting claims."

            try:
                tasks.append(
                    self.factory.create_task(
                        run_id=run_id,
                        problem=problem,
                        assigned_role=role,
                        objective=gap,
                        task_description=desc,
                        expected_output="Verified evidence excerpts resolving the identified gap.",
                        required_dimensions=dims,
                        requested_tools=tools,
                        input_evidence=existing_ids,
                        priority=1,
                        is_replan=True,
                    )
                )
            except AgentBudgetExceededError:
                break
        return tasks

    @staticmethod
    def _default_domain_tasks(problem: ProblemStatement) -> list[_PlannedTaskItem]:
        text = f"{problem.title} {problem.description}".lower()
        needs_data = any(k in text for k in ("ai", "ml", "dataset", "predict", "detection", "vision", "nlp"))
        data_role = (
            "Regional Dataset & ML Feasibility Investigator"
            if needs_data
            else "Infrastructure & Deployment Feasibility Investigator"
        )
        return [
            _PlannedTaskItem(
                assigned_role="Real-World Significance Investigator",
                objective=f"Verify real-world severity and stakeholder impact in India for: {problem.title[:70]}",
                task_description="Search government reports, domain articles, and Indian context statistics.",
                expected_output="Verified significance claims with source URLs.",
                required_dimensions=["significance"],
                requested_tools=["web_search", "extract_page"],
                priority=1,
            ),
            _PlannedTaskItem(
                assigned_role="Existing Solutions & Open-Source Investigator",
                objective=f"Discover commercial products, GitHub repos, and prior hackathon projects for: {problem.title[:70]}",
                task_description="Identify overlapping implementations and what remains unsolved.",
                expected_output="List of existing solutions and innovation gaps.",
                required_dimensions=["existing_solutions"],
                requested_tools=["github_search", "web_search", "patent_search"],
                priority=1,
            ),
            _PlannedTaskItem(
                assigned_role="Research Landscape Investigator",
                objective=f"Survey academic papers and state-of-the-art methods for: {problem.title[:70]}",
                task_description="Check arXiv/IEEE/ACM literature for proven approaches and limitations.",
                expected_output="Research-backed technical findings.",
                required_dimensions=["research"],
                requested_tools=["academic_search", "web_search"],
                priority=2,
            ),
            _PlannedTaskItem(
                assigned_role=data_role,
                objective=f"Assess dataset, API, and prototype feasibility for: {problem.title[:70]}",
                task_description="Investigate public datasets, regional coverage, and 36-hour prototype constraints.",
                expected_output="Feasibility and data availability evidence.",
                required_dimensions=["feasibility_data"],
                requested_tools=["dataset_search", "web_search"],
                priority=2,
            ),
        ]

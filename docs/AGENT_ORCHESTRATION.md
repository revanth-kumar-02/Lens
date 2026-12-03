# HackLens AI — Hybrid Dynamic Agent Orchestration

## 1. Architectural Principle

HackLens AI uses an **Orchestrator–Worker** architecture rather than a fixed team of static agent personas. The 19 LangGraph nodes (`src/hacklens/graph/nodes.py`) are deterministic execution infrastructure; all domain researchers are instantiated dynamically at runtime via `InvestigationPlanner` and `DynamicAgentFactory`.

---

## 2. Dynamic Task Lifecycle

```mermaid
sequenceDiagram
    participant Planner as InvestigationPlanner
    participant Factory as DynamicAgentFactory
    participant Graph as LangGraph Send()
    participant Runner as DynamicAgentRunner
    participant Tools as ToolRegistry
    participant Eval as EvidenceEngine

    Planner->>Factory: Propose domain-specific tasks
    Factory->>Factory: Check max_agent_instances & whitelist tools
    Factory-->>Graph: Return bounded AgentTask list
    Graph->>Runner: Parallel Send(execute_investigation_task)
    Runner->>Tools: Execute ONLY permitted_tools
    Tools-->>Runner: Sanitized search/page results
    Runner-->>Graph: Emit completed_tasks + collected_evidence
    Graph->>Eval: assess_evidence(problem, evidence)
    alt Evidence gaps exist & budget allows
        Eval-->>Planner: plan_replan_tasks(gaps)
    else Sufficient or budget exhausted
        Eval-->>Graph: Proceed to score_problem
    end
```

---

## 3. Tool Permission & Safety Model

- **Available Tools (`ToolRegistry.AVAILABLE_TOOL_NAMES`):** `web_search`, `academic_search`, `github_search`, `patent_search`, `dataset_search`, `extract_page`.
- **Least-Privilege Enforcement:** `DynamicAgentFactory.create_task()` filters `requested_tools` against the approved registry. At execution time, `ToolRegistry.execute()` verifies `tool_name in permitted_tools` and raises `ToolPermissionError` otherwise. LLMs cannot grant themselves new tools.
- **No Code Execution:** Workers never execute downloaded scripts or LLM-generated Python code.

---

## 4. Resource Budgeting, Concurrency & Stopping Conditions

Configured via `ExecutionBudget` (`src/hacklens/config.py`):

| Parameter | Default | Enforcement |
|---|---:|---|
| `max_agent_instances` | 60 | Enforced by `DynamicAgentFactory` (`AgentBudgetExceededError`) |
| `max_concurrent_tasks` | 5 | Enforced by LangGraph `max_concurrency` & `ThreadPoolExecutor` |
| `max_replan_cycles` | 2 | Enforced by `evaluate_evidence` routing |
| `max_llm_calls` | 150 | Enforced by `BudgetedGroqClient._reserve_call()` |
| `token_budget` | 300,000 | Enforced by `BudgetedGroqClient._reserve_call()` |
| `search_budget` | 80 | Enforced by `SearchOrchestrator._reserve_budget()` |
| `wall_clock_timeout_sec` | 600 | Run-level timeout bound |

### Scaling by Batch Size
In `create_investigation_plan`, initial tasks per problem scale inversely with batch size (`<=10` problems → up to 4 tasks; `11–25` → up to 2 tasks; `26–50` → 1 task) so a 50-problem batch never spawns unbounded agents.

### Stopping Conditions
1. All investigation dimensions (`significance`, `existing_solutions`, `research`, `feasibility_data`) are covered with no gaps.
2. `replan_cycle >= max_replan_cycles`.
3. `max_agent_instances`, `search_budget`, `max_llm_calls`, or `token_budget` is reached.

---

## 5. Failure Recovery, Interrupts & Resume

- **Checkpointing:** `SqliteSaver` (`data/checkpoints.db`) snapshots state after every node superstep using `thread_id = run_id`.
- **Partial Result Preservation:** `execute_investigation_task` catches per-worker exceptions, marks only that `AgentTask` as `FAILED`, and persists successful sibling tasks and evidence to SQLite.
- **Interrupts & Resume:** Both `build_hacklens_graph(..., interrupt_before_replan=True)` and `build_blueprint_graph(..., interrupt_for_approval=True)` support SQLite-backed interrupts and resume. `ResearchService.resume_run(run_id)` resumes the discovery/investigation graph from the last checkpoint.

# HackLens AI — Data Model & Schema Specification

All domain contracts are validated with **Pydantic v2** (`src/hacklens/models/domain.py`, `src/hacklens/models/scoring.py`, `src/hacklens/search/schemas.py`).

---

## 1. Core Enumerations

| Enum | Values |
|---|---|
| `ResearchStatus` | `initialized`, `discovering`, `investigating`, `replanning`, `evaluating`, `paused`, `completed`, `partial`, `failed` |
| `VerificationStatus` | `official_verified`, `secondary_reference`, `unverified` |
| `AgentExecutionStatus` | `pending`, `running`, `completed`, `failed`, `terminated` |
| `SourceType` | `official_portal`, `commercial_product`, `open_source_repo`, `academic_paper`, `previous_hackathon`, `patent`, `industry_report`, `news_or_blog`, `unknown` |
| `EpistemicStatus` | `Verified fact`, `Research-backed finding`, `Reasonable inference`, `Unverified assumption`, `Unknown` |
| `RecommendationCategory` | `Strong candidate`, `Promising candidate`, `Requires further investigation`, `Weak opportunity`, `Not recommended` |
| `ProviderName` | `duckduckgo`, `tavily` |

---

## 2. Domain & Orchestration Schemas

### `ResearchRun`
- `run_id: str` (PK), `user_id: str`, `query: str`, `hackathon_theme: str`, `hackathon_description: str`, `official_guidelines: str`
- `requested_batch_size: int` (`1..50`), `competition_profile: str`, `selected_sources: list[str]`
- `research_status: ResearchStatus`, `current_stage: str`, `team_id: str | None`, `created_at: str`, `completed_at: str | None`, `error_message: str | None`

### `DocumentExtractionResult` & `ThemeDiscoveryPlan`
- `DocumentExtractionResult`: `extraction_id`, `run_id`, `materials: list[UploadedMaterial]`, `hackathon_name`, `organizer`, `official_theme`, `competition_tracks`, `technical_domains_mentioned`, `problem_descriptions`, `eligibility_requirements`, `submission_deadline`, `evaluation_criteria`, `important_constraints`, `official_source_links`, `extracted_fields: list[ExtractedField]`, `uncertainties`, `discrepancies: list[ThemeDiscrepancy]`, `extraction_confidence`, `needs_clarification`, `confirmed_by_user`.
- `ThemeDiscoveryPlan`: `plan_id`, `run_id`, `interpretation: ThemeInterpretation`, `domains: list[TechnicalDomain]`, `search_strategy`, `source_priorities`, `is_user_modified: bool`, `original_ai_snapshot: dict`, `coverage_stats: list[DomainCoverageStat]`.

### `ProblemStatement`
- `problem_id`, `run_id`, `title`, `description`, `organizer`, `competition`, `theme`, `source_url`, `is_official_source: bool`, `publication_date`, `submission_deadline`, `eligibility`, `verification_status: VerificationStatus`, `deduplication_key`, `collected_at`, `screening_passed: bool`, `screening_notes`, `theme_relevance_score: float`, `matched_domains: list[str]`.

### `DynamicAgentSpec` & `AgentTask`
- `DynamicAgentSpec`: `agent_id`, `assigned_role`, `objective`, `task_description`, `input_evidence: list[str]`, `expected_output`, `required_research_dimensions: list[str]`, `permitted_tools: list[str]`, `dependencies: list[str]`, `priority (1..5)`, `max_iterations (1..10)`, `token_budget (500..32000)`, `execution_status`.
- `AgentTask`: `task_id`, `run_id`, `problem_id`, `agent_spec`, `role`, `objective`, `tool_permissions`, `task_status`, `retry_count`, `is_replan`, `output: dict`.

### `Evidence`
- `evidence_id`, `run_id`, `problem_id`, `task_id`, `source_url`, `source_type`, `source_date`, `retrieved_at`, `extracted_claim`, `evidence_excerpt`, `relevance (0..1)`, `reliability_assessment (0..1)`, `epistemic_status`, `dimension`, `contradicts_evidence_ids: list[str]`, `is_stale: bool`.

### `Evaluation` & Rubrics (`src/hacklens/models/scoring.py`)
- `Problem Quality` (100): Real-world significance (15), Innovation opportunity (15), Technical depth (15), Feasibility (15), Practical impact (15), Scalability (10), Clarity (10), Measurable outcomes (5).
- `Solution Quality` (100): Problem-solution fit (20), Technical validity (15), Innovation/differentiation (15), Data availability (10), Prototype feasibility (15), Measurable validation (10), Deployment/sustainability (10), Risk management (5).
- `Team Feasibility` (100): Team skill coverage (30), Dev time & scope (25), Data/infra availability (15), Integration complexity (15), Demonstration capability (15).

### `SolutionBlueprint`
- `blueprint_id`, `problem_id`, `run_id`, `team_id`, `team_adaptation_notes`, `problem_understanding`, `solution_research`, `proposed_solution`, `system_architecture`, `technology_stack: list[TechStackChoice]`, `database_and_api_design`, `implementation_roadmap: list[RoadmapPhase]`, `mvp_strategy`, `risks_and_validation`.

---

## 3. LangGraph Shared State (`HackLensState`)

Defined in `src/hacklens/graph/state.py` using `TypedDict` with `operator.add` reducers for parallel fan-out:
- `completed_tasks: Annotated[list[dict], operator.add]`
- `collected_evidence: Annotated[list[dict], operator.add]`
- `replan_events: Annotated[list[dict], operator.add]`
- `errors: Annotated[list[str], operator.add]`
- Large files/PDFs are **never** stored in graph state; only extracted metadata or `run_id` references are passed.

### Blueprint Subgraph State (`BlueprintState`)
Defined in `src/hacklens/graph/blueprint_graph.py`:
- `problem_id`, `team_id`, `problem_dict`, `team_dict`, `evidence_dicts`, `blueprint_dict`, `team_feasibility_score`, `quality_review_notes`, `approved`, `current_stage`.

---

## 4. SQLite Entity-Relationship Diagram

```mermaid
erDiagram
    research_runs ||--o| theme_plans : "has"
    research_runs ||--o| document_extractions : "has"
    research_runs ||--o{ problem_statements : "discovers"
    research_runs ||--o{ agent_tasks : "spawns"
    research_runs ||--o{ evidence : "collects"
    research_runs ||--o{ replan_events : "logs"
    research_runs ||--o{ evaluations : "produces"
    problem_statements ||--o| solution_blueprints : "generates"

    research_runs {
        TEXT run_id PK
        TEXT query
        TEXT hackathon_theme
        INTEGER requested_batch_size
        TEXT research_status
        TEXT current_stage
    }
    problem_statements {
        TEXT problem_id PK
        TEXT run_id FK
        TEXT title
        TEXT source_url
        TEXT deduplication_key
        REAL theme_relevance_score
    }
    evidence {
        TEXT evidence_id PK
        TEXT run_id FK
        TEXT problem_id
        TEXT source_url
        TEXT epistemic_status
        TEXT dimension
    }
```

### Indexes
- `idx_problems_run` on `problem_statements(run_id)`
- `idx_problems_dedup` on `problem_statements(deduplication_key)`
- `idx_tasks_run_problem` on `agent_tasks(run_id, problem_id)`
- `idx_evidence_run_problem` on `evidence(run_id, problem_id)`
- `idx_eval_run_problem` on `evaluations(run_id, problem_id)`

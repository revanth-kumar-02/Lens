"""Section 11: Team-aware, evidence-backed Solution Blueprint Generator."""

from __future__ import annotations

import logging
from pydantic import BaseModel, Field

from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import (
    Evidence,
    HackathonMVPStrategy,
    ProblemStatement,
    ProblemUnderstanding,
    ProposedSolutionSection,
    RisksAndValidationSection,
    RoadmapPhase,
    SolutionBlueprint,
    SolutionResearchSection,
    SystemArchitectureSection,
    TeamProfile,
    TechStackChoice,
)
from hacklens.tools.search import SearchService

logger = logging.getLogger(__name__)


class _LLMBlueprintOutput(BaseModel):
    team_adaptation_notes: str
    problem_understanding: ProblemUnderstanding
    solution_research: SolutionResearchSection
    proposed_solution: ProposedSolutionSection
    system_architecture: SystemArchitectureSection
    technology_stack: list[TechStackChoice] = Field(default_factory=list)
    database_and_api_design: str
    implementation_roadmap: list[RoadmapPhase] = Field(default_factory=list)
    mvp_strategy: HackathonMVPStrategy
    risks_and_validation: RisksAndValidationSection


class BlueprintGenerator:
    """Researches a selected problem and generates a team-adapted implementation blueprint."""

    def __init__(
        self,
        llm_client: BudgetedGroqClient | None = None,
        search_service: SearchService | None = None,
    ) -> None:
        self.llm_client = llm_client
        self.search_service = search_service

    def generate(
        self,
        problem: ProblemStatement,
        evidence_items: list[Evidence],
        team: TeamProfile,
        run_research_if_sparse: bool = True,
    ) -> SolutionBlueprint:
        """Generate a complete 8-section SolutionBlueprint grounded in evidence & TeamProfile."""
        combined_evidence = list(evidence_items)
        extra_links: list[str] = []

        if run_research_if_sparse and self.search_service and len(combined_evidence) < 4:
            for q in (
                f"{problem.title} open source github",
                f"{problem.title} research paper architecture",
            ):
                try:
                    results = self.search_service.search(q, max_results=3)
                    for r in results:
                        if r.url:
                            extra_links.append(r.url)
                except Exception as exc:
                    logger.debug("Blueprint supplemental search skipped: %s", exc)

        if self.llm_client and self.llm_client.is_configured:
            try:
                ev_text = "\n".join(
                    f"[{e.dimension}] ({e.epistemic_status.value}) {e.extracted_claim} | Source: {e.source_url}"
                    for e in combined_evidence[:20]
                )
                if extra_links:
                    ev_text += "\nSupplemental URLs:\n" + "\n".join(extra_links[:6])

                team_ctx = (
                    f"Team '{team.name}': {team.members} members, {team.available_dev_time_hours}h available, "
                    f"Budget: INR {team.budget_inr}.\n"
                    f"Languages: {', '.join(team.programming_languages)} | Frameworks: {', '.join(team.frameworks)}\n"
                    f"Experience -> AI/ML: {team.ai_ml_experience}, Backend: {team.backend_experience}, "
                    f"Frontend: {team.frontend_experience}, Mobile: {team.mobile_experience}\n"
                    f"Cloud: {', '.join(team.cloud_infra_skills)} | Hardware: {team.hardware_availability}\n"
                    f"APIs: {', '.join(team.external_api_availability)} | Datasets: {team.dataset_availability}"
                )

                out = self.llm_client.invoke_structured(
                    _LLMBlueprintOutput,
                    system_prompt=(
                        "You are HackLens AI's Principal Solutions Architect. "
                        "Produce a rigorous, realistic, evidence-backed implementation blueprint. "
                        "CRITICAL: Adapt the technology stack, architecture, and 8-phase roadmap strictly to the "
                        "team's actual skills, hours, hardware, and budget. Never recommend technologies the team cannot build. "
                        "Justify every technology choice with responsibility, alternatives, and constraints."
                    ),
                    user_prompt=(
                        f"Problem Title: {problem.title}\n"
                        f"Competition: {problem.competition} | Organizer: {problem.organizer}\n"
                        f"Source URL: {problem.source_url}\n"
                        f"Description:\n{problem.description[:2000]}\n\n"
                        f"Team Profile:\n{team_ctx}\n\n"
                        f"Collected Research Evidence:\n{ev_text or 'No external evidence yet; state assumptions explicitly.'}"
                    ),
                )
                return SolutionBlueprint(
                    problem_id=problem.problem_id,
                    run_id=problem.run_id,
                    team_id=team.team_id,
                    team_adaptation_notes=out.team_adaptation_notes,
                    problem_understanding=out.problem_understanding,
                    solution_research=out.solution_research,
                    proposed_solution=out.proposed_solution,
                    system_architecture=out.system_architecture,
                    technology_stack=out.technology_stack,
                    database_and_api_design=out.database_and_api_design,
                    implementation_roadmap=out.implementation_roadmap,
                    mvp_strategy=out.mvp_strategy,
                    risks_and_validation=out.risks_and_validation,
                )
            except Exception as exc:
                logger.warning("LLM blueprint generation fallback triggered: %s", exc)

        return self._build_team_aware_fallback(problem, combined_evidence, extra_links, team)

    def regenerate_section(
        self,
        blueprint: SolutionBlueprint,
        section_key: str,
        problem: ProblemStatement,
        evidence_items: list[Evidence],
        team: TeamProfile,
    ) -> SolutionBlueprint:
        """Regenerate a single blueprint section while preserving the rest."""
        fresh = self.generate(problem, evidence_items, team, run_research_if_sparse=False)
        if hasattr(blueprint, section_key) and hasattr(fresh, section_key):
            setattr(blueprint, section_key, getattr(fresh, section_key))
        return blueprint

    @staticmethod
    def _build_team_aware_fallback(
        problem: ProblemStatement,
        evidence_items: list[Evidence],
        extra_links: list[str],
        team: TeamProfile,
    ) -> SolutionBlueprint:
        primary_lang = team.programming_languages[0] if team.programming_languages else "Python"
        backend_fw = next(
            (f for f in team.frameworks if f.lower() in ("fastapi", "django", "flask", "express", "nestjs")),
            "FastAPI",
        )
        frontend_fw = next(
            (f for f in team.frameworks if f.lower() in ("react", "next.js", "nextjs", "vue", "streamlit", "flutter")),
            "React",
        )
        hours = team.available_dev_time_hours
        is_tight = hours <= 36

        ev_urls = list(dict.fromkeys([problem.source_url, *[e.source_url for e in evidence_items], *extra_links]))[:12]
        ev_claims = [e.extracted_claim for e in evidence_items]

        mermaid = (
            "flowchart LR\n"
            f'    U["Target User / Operator"] --> FE["{frontend_fw} Client"]\n'
            f'    FE -->|REST / JSON| API["{backend_fw} Backend ({primary_lang})"]\n'
            '    API --> DB[("SQLite / Postgres Store")]\n'
            '    API --> AI["Inference & Validation Module"]\n'
            '    AI --> EXT["External APIs / Datasets"]'
        )

        stack = [
            TechStackChoice(
                category="Programming Language",
                technology=primary_lang,
                justification=f"Matches team's existing proficiency ({', '.join(team.programming_languages)}).",
                responsibility="Core backend services, data processing, and orchestration.",
                alternatives=["TypeScript", "Go"],
                constraints=f"Must stay within {hours}h build window.",
            ),
            TechStackChoice(
                category="Backend Framework",
                technology=backend_fw,
                justification=f"Rapid API prototyping with team backend experience ({team.backend_experience}).",
                responsibility="REST endpoints, validation, and business logic.",
                alternatives=["Flask", "Express"],
                constraints="Keep endpoints stateless for quick deployment.",
            ),
            TechStackChoice(
                category="Frontend Framework",
                technology=frontend_fw,
                justification=f"Aligns with team frontend experience ({team.frontend_experience}) for a clean live demo.",
                responsibility="Interactive operator dashboard and live demonstration UI.",
                alternatives=["Streamlit", "Next.js"],
                constraints="Prioritize core workflow screens over custom animations.",
            ),
            TechStackChoice(
                category="Database",
                technology="SQLite (MVP) -> PostgreSQL (Prod)",
                justification="Zero-ops local persistence for hackathon demo with clean migration path.",
                responsibility="Structured storage of records, logs, and evaluation outputs.",
                alternatives=["PostgreSQL", "Supabase"],
                constraints=f"Budget constraint: INR {team.budget_inr}.",
            ),
            TechStackChoice(
                category="AI/ML & External APIs",
                technology=", ".join(team.external_api_availability[:2]) or "Hosted Inference API",
                justification=f"Avoids heavy local GPU training given hardware: {team.hardware_availability}.",
                responsibility="Domain inference, classification, and structured synthesis.",
                alternatives=["Lightweight quantized local model"],
                constraints=f"Team AI/ML experience: {team.ai_ml_experience}; hardware: {team.hardware_availability}.",
            ),
        ]

        h_unit = max(1, hours // 8)
        roadmap = [
            RoadmapPhase(
                phase_number=1,
                phase_name="Project Initialization",
                tasks=["Initialize Git repo, virtual env, linting, and .env secrets."],
                deliverables=["Runnable skeleton repository and dependency lockfile."],
                dependencies=["None"],
                estimated_effort=f"{max(1, h_unit // 2)}h",
                completion_criteria="App boots locally with healthcheck endpoint.",
            ),
            RoadmapPhase(
                phase_number=2,
                phase_name="Core Architecture",
                tasks=["Define Pydantic schemas, service interfaces, and error handling."],
                deliverables=["Typed domain models and module boundaries."],
                dependencies=["Phase 1"],
                estimated_effort=f"{h_unit}h",
                completion_criteria="Core data contracts pass unit validation.",
            ),
            RoadmapPhase(
                phase_number=3,
                phase_name="Database and Backend",
                tasks=["Implement SQLite/Postgres schema and core REST endpoints."],
                deliverables=["CRUD persistence and API endpoints."],
                dependencies=["Phase 2"],
                estimated_effort=f"{h_unit + 1}h",
                completion_criteria="End-to-end API requests persist and retrieve data.",
            ),
            RoadmapPhase(
                phase_number=4,
                phase_name="Frontend Implementation",
                tasks=["Build primary user workflow, input forms, and result views."],
                deliverables=["Interactive UI connected to backend API."],
                dependencies=["Phase 3"],
                estimated_effort=f"{h_unit + 1}h",
                completion_criteria="User can complete primary flow from browser.",
            ),
            RoadmapPhase(
                phase_number=5,
                phase_name="AI/ML Integration",
                tasks=["Wire inference pipeline, structured outputs, and fallback logic."],
                deliverables=["Working AI/analytics module with deterministic fallback."],
                dependencies=["Phase 3"],
                estimated_effort=f"{h_unit}h",
                completion_criteria="Live inference returns validated structured outputs.",
            ),
            RoadmapPhase(
                phase_number=6,
                phase_name="External Integrations",
                tasks=["Connect required external APIs/datasets with retry & timeout guards."],
                deliverables=["Resilient integration adapters."],
                dependencies=["Phase 3"],
                estimated_effort=f"{max(1, h_unit // 2)}h",
                completion_criteria="External calls handle timeouts gracefully.",
            ),
            RoadmapPhase(
                phase_number=7,
                phase_name="Testing and Validation",
                tasks=["Write unit/integration tests and benchmark against sample cases."],
                deliverables=["Automated test suite and validation metrics."],
                dependencies=["Phases 4, 5, 6"],
                estimated_effort=f"{h_unit}h",
                completion_criteria="All critical path tests pass.",
            ),
            RoadmapPhase(
                phase_number=8,
                phase_name="Deployment and Demonstration",
                tasks=["Package container/cloud deploy, seed demo data, rehearse 3-min pitch."],
                deliverables=["Live deployed URL and reproducible demo script."],
                dependencies=["Phase 7"],
                estimated_effort=f"{h_unit}h",
                completion_criteria="Live demo runs end-to-end without manual intervention.",
            ),
        ]

        return SolutionBlueprint(
            problem_id=problem.problem_id,
            run_id=problem.run_id,
            team_id=team.team_id,
            team_adaptation_notes=(
                f"Adapted for '{team.name}' ({team.members} members, {hours}h, INR {team.budget_inr}, "
                f"Hardware: {team.hardware_availability}). Prioritized hosted APIs and SQLite to avoid "
                "unrealistic infrastructure overhead."
            ),
            problem_understanding=ProblemUnderstanding(
                problem_context=problem.description[:600],
                stakeholders=[problem.organizer, "End beneficiaries / field operators", "Competition evaluators"],
                root_causes=["Fragmented existing workflows", "Lack of real-time, verifiable decision support"],
                actual_requirements=[
                    "Accurate, domain-aligned processing",
                    "Low-friction operator interface",
                    "Verifiable outputs with source traceability",
                ],
                constraints_and_assumptions=[
                    f"Must be demonstrable within {hours}h hackathon window",
                    f"Dataset constraint: {team.dataset_availability}",
                ],
            ),
            solution_research=SolutionResearchSection(
                existing_products=ev_claims[:3] or ["General commercial tools lack localized Indian context."],
                research_papers=[c for c in ev_claims if "paper" in c.lower() or "arxiv" in c.lower()] or ["Refer to linked academic sources."],
                open_source_projects=[u for u in ev_urls if "github.com" in u] or ["Open-source baseline components available."],
                previous_implementations=["Prior hackathon prototypes often omit validation and fallback handling."],
                limitations_and_opportunities=["Opportunity to combine domain-specific workflow with verifiable evidence."],
                source_links=ev_urls,
            ),
            proposed_solution=ProposedSolutionSection(
                recommended_solution=f"Modular {backend_fw} + {frontend_fw} platform tailored to '{problem.title[:70]}'.",
                how_it_works=(
                    "Ingests domain inputs, validates data, executes structured analysis/inference, "
                    "and surfaces actionable, evidence-backed outputs in an operator dashboard."
                ),
                core_features=[
                    "Structured input ingestion & validation",
                    "Core domain analysis / inference engine",
                    "Evidence & confidence reporting",
                    "Exportable summary report",
                ],
                key_components=[f"{frontend_fw} UI", f"{backend_fw} API", "Inference Adapter", "SQLite/Postgres Store"],
                suitability_rationale=f"Directly matches team's {primary_lang}/{backend_fw} strengths within {hours}h.",
                differentiation="Focuses on verifiable outputs, graceful fallbacks, and hackathon-ready deployment.",
            ),
            system_architecture=SystemArchitectureSection(
                mermaid_diagram=mermaid,
                component_responsibilities=[
                    f"{frontend_fw} UI: Captures inputs and renders live results.",
                    f"{backend_fw} API: Orchestrates validation, inference, and persistence.",
                    "Inference Module: Executes domain logic with fallback safety.",
                    "Database: Stores runs, inputs, and audit logs.",
                ],
                data_flow="User Input -> API Validation -> Inference/Analysis -> Persistence -> Dashboard Render",
                external_integrations=team.external_api_availability or ["Public REST APIs"],
                backend_frontend_interactions="JSON over REST with explicit loading and error states.",
                ai_ml_components=["Hosted LLM/ML API inference with Pydantic schema validation"],
            ),
            technology_stack=stack,
            database_and_api_design=(
                "Core tables: `records`, `analysis_results`, `audit_logs`. "
                "Core endpoints: `POST /api/analyze`, `GET /api/results/{id}`, `GET /api/health`."
            ),
            implementation_roadmap=roadmap,
            mvp_strategy=HackathonMVPStrategy(
                minimum_viable_prototype="End-to-end working slice for the primary user workflow with live demo data.",
                essential_features=["Core ingestion", "Primary analysis/inference", "Result dashboard"],
                optional_features=["CSV/PDF export", "Multi-user auth"] if not is_tight else ["PDF export"],
                future_improvements=["Multi-tenant RBAC", "Horizontal worker scaling", "Custom model fine-tuning"],
                do_not_attempt=[
                    "Training custom foundation models from scratch",
                    "Complex microservices / Kubernetes setup for a 36h demo",
                ],
            ),
            risks_and_validation=RisksAndValidationSection(
                technical_risks=["External API latency or rate limits during live judging."],
                data_availability_issues=[f"Team dataset status: {team.dataset_availability}"],
                api_dependencies=team.external_api_availability or ["External inference API"],
                security_privacy_concerns=["Keep API keys in .env; sanitize all user/external inputs."],
                scalability_limitations=["SQLite single-writer lock under high concurrency (migrate to Postgres post-hackathon)."],
                assumptions_to_validate=["Target users can provide required input format cleanly."],
                demonstration_plan="Run a live end-to-end test case on stage + show pre-verified benchmark metrics.",
                testing_strategy="Unit tests for core logic, mocked API fallback tests, and end-to-end smoke test.",
            ),
        )

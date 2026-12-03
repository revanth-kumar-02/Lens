"""Core Pydantic domain entities for HackLens AI."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class ResearchStatus(str, Enum):
    INITIALIZED = "initialized"
    DISCOVERING = "discovering"
    INVESTIGATING = "investigating"
    REPLANNING = "replanning"
    EVALUATING = "evaluating"
    PAUSED = "paused"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class VerificationStatus(str, Enum):
    OFFICIAL_VERIFIED = "official_verified"
    SECONDARY_REFERENCE = "secondary_reference"
    UNVERIFIED = "unverified"


class AgentExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    TERMINATED = "terminated"


class SourceType(str, Enum):
    OFFICIAL_PORTAL = "official_portal"
    COMMERCIAL_PRODUCT = "commercial_product"
    OPEN_SOURCE_REPO = "open_source_repo"
    ACADEMIC_PAPER = "academic_paper"
    PREVIOUS_HACKATHON = "previous_hackathon"
    PATENT = "patent"
    INDUSTRY_REPORT = "industry_report"
    NEWS_OR_BLOG = "news_or_blog"
    UNKNOWN = "unknown"


class EpistemicStatus(str, Enum):
    VERIFIED_FACT = "Verified fact"
    RESEARCH_BACKED = "Research-backed finding"
    REASONABLE_INFERENCE = "Reasonable inference"
    UNVERIFIED_ASSUMPTION = "Unverified assumption"
    UNKNOWN = "Unknown"


class RecommendationCategory(str, Enum):
    STRONG_CANDIDATE = "Strong candidate"
    PROMISING_CANDIDATE = "Promising candidate"
    REQUIRES_FURTHER_INVESTIGATION = "Requires further investigation"
    WEAK_OPPORTUNITY = "Weak opportunity"
    NOT_RECOMMENDED = "Not recommended"


class ExtractedField(BaseModel):
    """Single extracted or AI-inferred datum with document provenance."""

    field_name: str
    value: str
    extraction_type: str = "explicit"  # "explicit" or "inferred"
    source_filename: str = ""
    source_location: str = ""  # e.g., "Page 1", "Poster Header"
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)


class UploadedMaterial(BaseModel):
    """Metadata for an uploaded hackathon poster, screenshot, or PDF."""

    material_id: str = Field(default_factory=lambda: new_id("mat"))
    filename: str
    mime_type: str
    size_bytes: int = 0
    page_count: int = 1
    raw_text_excerpt: str = ""


class ThemeDiscrepancy(BaseModel):
    """Disagreement between manual user input and uploaded document extraction."""

    field: str
    manual_value: str
    document_value: str
    resolution_status: str = "unresolved"  # unresolved | kept_manual | kept_document | custom


class ThemeOption(BaseModel):
    """Structured theme option extracted from a competition poster, screenshot, or PDF."""

    option_number: int
    exact_theme_title: str
    theme_description: str = ""
    supporting_text: str = ""
    page_reference: str = "Page 1"
    confidence: float = Field(default=0.8, ge=0.0, le=1.0)


class ExtractedCompetitionMaterial(BaseModel):
    """Normalized extraction payload for any hackathon material (official or unofficial)."""

    document_id: str = Field(default_factory=lambda: new_id("doc"))
    document_type: str = "poster_image"  # poster_image | screenshot | pdf | brochure
    extracted_text: str = ""
    hackathon_name: str | None = None
    organizer_name: str | None = None
    theme_options: list[ThemeOption] = Field(default_factory=list)
    competition_tracks: list[str] = Field(default_factory=list)
    event_details: str = ""
    submission_deadline: str | None = None
    evaluation_criteria: list[str] = Field(default_factory=list)
    extraction_method: str = "ocr"  # ocr | vision | pdf_text | hybrid
    extraction_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    page_references: list[str] = Field(default_factory=list)
    unresolved_fields: list[str] = Field(default_factory=list)


class DocumentExtractionResult(BaseModel):
    """Structured output from AI document intelligence (OCR/Vision/PDF)."""

    extraction_id: str = Field(default_factory=lambda: new_id("doc"))
    run_id: str = ""
    materials: list[UploadedMaterial] = Field(default_factory=list)
    structured_materials: list[ExtractedCompetitionMaterial] = Field(default_factory=list)
    theme_options: list[ThemeOption] = Field(default_factory=list)
    hackathon_name: str | None = None
    organizer: str | None = None
    official_theme: str | None = None
    competition_tracks: list[str] = Field(default_factory=list)
    technical_domains_mentioned: list[str] = Field(default_factory=list)
    problem_descriptions: list[str] = Field(default_factory=list)
    eligibility_requirements: str | None = None
    submission_deadline: str | None = None
    evaluation_criteria: list[str] = Field(default_factory=list)
    important_constraints: list[str] = Field(default_factory=list)
    official_source_links: list[str] = Field(default_factory=list)
    extracted_fields: list[ExtractedField] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    discrepancies: list[ThemeDiscrepancy] = Field(default_factory=list)
    extraction_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_clarification: bool = False
    clarification_prompt: str = ""
    confirmed_by_user: bool = False
    created_at: str = Field(default_factory=utc_now_iso)


class ThemeResolution(BaseModel):
    """Structured separation of user intent, conversation references, and resolved theme."""

    original_user_message: str
    detected_intent: str = "unknown"  # explicit_theme | select_option | find_problems | correct_theme | clarify | unknown
    uploaded_material_references: list[str] = Field(default_factory=list)
    extracted_theme_options: list[str] = Field(default_factory=list)
    selected_option_index: int | None = None
    selected_theme: str | None = None
    selection_method: str = "Unresolved"
    selection_source: str = "Unresolved"
    extraction_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    resolution_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    requires_clarification: bool = False
    clarification_reason: str = ""


class DomainValidationResult(BaseModel):
    """Quality gate result for dynamically generated technical domains."""

    passed: bool = True
    issues: list[str] = Field(default_factory=list)
    rejected_domains: list[str] = Field(default_factory=list)


class TechnicalDomain(BaseModel):
    """Dynamically discovered technical domain derived from a hackathon theme."""

    domain_id: str = Field(default_factory=lambda: new_id("dom"))
    name: str
    description: str = ""
    subdomains: list[str] = Field(default_factory=list)
    technical_concepts: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    relevance_score: float = Field(default=0.75, ge=0.0, le=1.0)
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    search_priority: int = Field(default=2, ge=1, le=5)
    relevance_explanation: str = ""
    allocated_budget: int = Field(default=4, ge=1, le=50)
    source_queries: dict[str, list[str]] = Field(default_factory=dict)
    is_newly_discovered: bool = False
    deprioritized: bool = False


class ThemeInterpretation(BaseModel):
    """Semantic interpretation of a hackathon theme."""

    theme: str
    description: str = ""
    official_guidelines: str = ""
    semantic_summary: str = ""
    intended_objectives: list[str] = Field(default_factory=list)
    technical_concepts: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    complexity_level: str = "moderate"


class DomainCoverageStat(BaseModel):
    """Coverage and yield statistics for a single technical domain."""

    domain_name: str
    queries_executed: int = 0
    results_found: int = 0
    relevant_kept: int = 0
    coverage_ratio: float = 0.0
    status: str = "pending"


class ThemeDiscoveryPlan(BaseModel):
    """Complete FR-00 theme intelligence plan with HITL auditability."""

    plan_id: str = Field(default_factory=lambda: new_id("tplan"))
    run_id: str = ""
    interpretation: ThemeInterpretation
    domains: list[TechnicalDomain] = Field(default_factory=list)
    search_strategy: str = ""
    source_priorities: dict[str, int] = Field(default_factory=dict)
    is_user_modified: bool = False
    original_ai_snapshot: dict[str, Any] = Field(default_factory=dict)
    coverage_stats: list[DomainCoverageStat] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


# --- Conversation-First Interaction Model ---


class ConversationMessage(BaseModel):
    message_id: str = Field(default_factory=lambda: new_id("msg"))
    role: str  # "user" | "assistant"
    content: str
    attachments: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)


class ConversationSession(BaseModel):
    conversation_id: str = Field(default_factory=lambda: new_id("conv"))
    title: str = "New Hackathon Research"
    run_id: str | None = None
    messages: list[ConversationMessage] = Field(default_factory=list)
    uploaded_filenames: list[str] = Field(default_factory=list)
    extracted_theme_options: list[str] = Field(default_factory=list)
    extracted_theme: str = ""
    theme_resolution: dict[str, Any] = Field(default_factory=dict)
    theme_approval_status: str = "none"  # none | pending_confirmation | needs_clarification | approved
    research_status: str = "idle"
    current_graph_checkpoint: str = ""
    selected_problem_id: str | None = None
    current_workspace_view: str = "Research Chat"
    draft_theme_plan: dict[str, Any] = Field(default_factory=dict)
    doc_extraction: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class ResearchRun(BaseModel):
    run_id: str = Field(default_factory=lambda: new_id("run"))
    user_id: str = "default_user"
    query: str
    hackathon_theme: str = ""
    hackathon_description: str = ""
    official_guidelines: str = ""
    requested_batch_size: int = Field(default=50, ge=1, le=50)
    competition_profile: str = "general_india"
    selected_sources: list[str] = Field(default_factory=list)
    research_status: ResearchStatus = ResearchStatus.INITIALIZED
    current_stage: str = "initialize_run"
    team_id: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    completed_at: str | None = None
    error_message: str | None = None


class ProblemStatement(BaseModel):
    problem_id: str = Field(default_factory=lambda: new_id("prob"))
    run_id: str = ""
    title: str
    description: str
    organizer: str = "Unknown Organizer"
    competition: str = "Unknown Competition"
    theme: str = "General"
    source_url: str
    is_official_source: bool = False
    publication_date: str | None = None
    submission_deadline: str | None = None
    eligibility: str | None = None
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    deduplication_key: str = ""
    collected_at: str = Field(default_factory=utc_now_iso)
    screening_passed: bool = True
    screening_notes: str = ""
    theme_relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)
    matched_domains: list[str] = Field(default_factory=list)


class DynamicAgentSpec(BaseModel):
    """Structured definition for a dynamically instantiated task-specific agent."""

    agent_id: str = Field(default_factory=lambda: new_id("agt"))
    assigned_role: str
    objective: str
    task_description: str
    input_evidence: list[str] = Field(default_factory=list)
    expected_output: str
    required_research_dimensions: list[str] = Field(default_factory=list)
    permitted_tools: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    priority: int = Field(default=2, ge=1, le=5)
    max_iterations: int = Field(default=3, ge=1, le=10)
    token_budget: int = Field(default=4000, ge=500, le=32000)
    execution_status: AgentExecutionStatus = AgentExecutionStatus.PENDING


class AgentTask(BaseModel):
    task_id: str = Field(default_factory=lambda: new_id("tsk"))
    run_id: str
    problem_id: str
    agent_spec: DynamicAgentSpec
    role: str
    objective: str
    tool_permissions: list[str] = Field(default_factory=list)
    task_status: AgentExecutionStatus = AgentExecutionStatus.PENDING
    retry_count: int = 0
    is_replan: bool = False
    output: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)
    completed_at: str | None = None


class Evidence(BaseModel):
    evidence_id: str = Field(default_factory=lambda: new_id("ev"))
    run_id: str = ""
    problem_id: str
    task_id: str = ""
    source_url: str
    source_type: SourceType = SourceType.UNKNOWN
    source_date: str | None = None
    retrieved_at: str = Field(default_factory=utc_now_iso)
    extracted_claim: str
    evidence_excerpt: str
    relevance: float = Field(default=0.5, ge=0.0, le=1.0)
    reliability_assessment: float = Field(default=0.5, ge=0.0, le=1.0)
    epistemic_status: EpistemicStatus = EpistemicStatus.RESEARCH_BACKED
    dimension: str = "general"
    contradicts_evidence_ids: list[str] = Field(default_factory=list)
    is_stale: bool = False


class ReplanEvent(BaseModel):
    replan_id: str = Field(default_factory=lambda: new_id("rpl"))
    run_id: str
    problem_id: str
    cycle_number: int
    evidence_gap: str
    spawned_roles: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)


class TeamProfile(BaseModel):
    team_id: str = Field(default_factory=lambda: new_id("team"))
    name: str = "Default Hackathon Team"
    members: int = Field(default=4, ge=1, le=20)
    member_names: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=lambda: ["Python", "TypeScript"])
    frameworks: list[str] = Field(default_factory=lambda: ["FastAPI", "React", "LangGraph"])
    ai_ml_experience: str = "Intermediate"
    backend_experience: str = "Intermediate"
    frontend_experience: str = "Intermediate"
    mobile_experience: str = "Beginner"
    cloud_infra_skills: list[str] = Field(default_factory=lambda: ["Docker", "AWS"])
    hardware_availability: str = "Standard laptops only"
    available_dev_time_hours: int = Field(default=36, ge=4, le=1000)
    budget_inr: int = Field(default=2000, ge=0)
    external_api_availability: list[str] = Field(default_factory=lambda: ["Groq", "OpenStreetMap"])
    dataset_availability: str = "Public datasets only"
    previous_project_experience: str = "Built full-stack web and AI prototypes"
    updated_at: str = Field(default_factory=utc_now_iso)


class SolutionProposal(BaseModel):
    solution_id: str = Field(default_factory=lambda: new_id("sol"))
    problem_id: str
    title: str
    summary: str
    architecture_notes: str = ""
    tech_stack: list[str] = Field(default_factory=list)
    is_ai_hypothesis: bool = False
    hypothesis_disclaimer: str = ""
    created_at: str = Field(default_factory=utc_now_iso)


class Evaluation(BaseModel):
    evaluation_id: str = Field(default_factory=lambda: new_id("eval"))
    run_id: str = ""
    problem_id: str
    solution_id: str | None = None
    problem_score: float = Field(default=0.0, ge=0.0, le=100.0)
    solution_score: float | None = Field(default=None, ge=0.0, le=100.0)
    team_score: float = Field(default=0.0, ge=0.0, le=100.0)
    competitive_readiness_score: float = Field(default=0.0, ge=0.0, le=100.0)
    evidence_coverage: float = Field(default=0.0, ge=0.0, le=1.0)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    recommendation: RecommendationCategory = RecommendationCategory.REQUIRES_FURTHER_INVESTIGATION
    risk_summary: str = ""
    rejection_reasons: list[str] = Field(default_factory=list)
    problem_breakdown: list[dict[str, Any]] = Field(default_factory=list)
    solution_breakdown: list[dict[str, Any]] = Field(default_factory=list)
    team_breakdown: list[dict[str, Any]] = Field(default_factory=list)
    competitive_readiness_notes: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=utc_now_iso)


class RunMetrics(BaseModel):
    llm_calls: int = 0
    tokens_used: int = 0
    search_calls: int = 0
    agents_instantiated: int = 0
    tasks_completed: int = 0
    tasks_failed: int = 0
    replan_cycles_used: int = 0
    elapsed_seconds: float = 0.0
    search_provider_metrics: dict[str, Any] = Field(default_factory=dict)


# --- Section 11: Solution Blueprint Generator Models ---


class ProblemUnderstanding(BaseModel):
    problem_context: str = ""
    stakeholders: list[str] = Field(default_factory=list)
    root_causes: list[str] = Field(default_factory=list)
    actual_requirements: list[str] = Field(default_factory=list)
    constraints_and_assumptions: list[str] = Field(default_factory=list)


class SolutionResearchSection(BaseModel):
    existing_products: list[str] = Field(default_factory=list)
    research_papers: list[str] = Field(default_factory=list)
    open_source_projects: list[str] = Field(default_factory=list)
    previous_implementations: list[str] = Field(default_factory=list)
    limitations_and_opportunities: list[str] = Field(default_factory=list)
    source_links: list[str] = Field(default_factory=list)


class ProposedSolutionSection(BaseModel):
    recommended_solution: str = ""
    how_it_works: str = ""
    core_features: list[str] = Field(default_factory=list)
    key_components: list[str] = Field(default_factory=list)
    suitability_rationale: str = ""
    differentiation: str = ""


class SystemArchitectureSection(BaseModel):
    mermaid_diagram: str = ""
    component_responsibilities: list[str] = Field(default_factory=list)
    data_flow: str = ""
    external_integrations: list[str] = Field(default_factory=list)
    backend_frontend_interactions: str = ""
    ai_ml_components: list[str] = Field(default_factory=list)


class TechStackChoice(BaseModel):
    category: str
    technology: str
    justification: str
    responsibility: str
    alternatives: list[str] = Field(default_factory=list)
    constraints: str = ""


class RoadmapPhase(BaseModel):
    phase_number: int
    phase_name: str
    tasks: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    estimated_effort: str = ""
    completion_criteria: str = ""


class HackathonMVPStrategy(BaseModel):
    minimum_viable_prototype: str = ""
    essential_features: list[str] = Field(default_factory=list)
    optional_features: list[str] = Field(default_factory=list)
    future_improvements: list[str] = Field(default_factory=list)
    do_not_attempt: list[str] = Field(default_factory=list)


class RisksAndValidationSection(BaseModel):
    technical_risks: list[str] = Field(default_factory=list)
    data_availability_issues: list[str] = Field(default_factory=list)
    api_dependencies: list[str] = Field(default_factory=list)
    security_privacy_concerns: list[str] = Field(default_factory=list)
    scalability_limitations: list[str] = Field(default_factory=list)
    assumptions_to_validate: list[str] = Field(default_factory=list)
    demonstration_plan: str = ""
    testing_strategy: str = ""


class SolutionBlueprint(BaseModel):
    blueprint_id: str = Field(default_factory=lambda: new_id("bp"))
    problem_id: str
    run_id: str = ""
    team_id: str = ""
    team_adaptation_notes: str = ""
    problem_understanding: ProblemUnderstanding = Field(default_factory=ProblemUnderstanding)
    solution_research: SolutionResearchSection = Field(default_factory=SolutionResearchSection)
    proposed_solution: ProposedSolutionSection = Field(default_factory=ProposedSolutionSection)
    system_architecture: SystemArchitectureSection = Field(default_factory=SystemArchitectureSection)
    technology_stack: list[TechStackChoice] = Field(default_factory=list)
    database_and_api_design: str = ""
    implementation_roadmap: list[RoadmapPhase] = Field(default_factory=list)
    mvp_strategy: HackathonMVPStrategy = Field(default_factory=HackathonMVPStrategy)
    risks_and_validation: RisksAndValidationSection = Field(default_factory=RisksAndValidationSection)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


# --- Conversation-First Interaction Model ---


class ConversationMessage(BaseModel):
    message_id: str = Field(default_factory=lambda: new_id("msg"))
    role: str  # "user" | "assistant"
    content: str
    attachments: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)


class ConversationSession(BaseModel):
    conversation_id: str = Field(default_factory=lambda: new_id("conv"))
    title: str = "New Hackathon Research"
    run_id: str | None = None
    messages: list[ConversationMessage] = Field(default_factory=list)
    uploaded_filenames: list[str] = Field(default_factory=list)
    extracted_theme_options: list[str] = Field(default_factory=list)
    extracted_theme: str = ""
    theme_resolution: dict[str, Any] = Field(default_factory=dict)
    theme_approval_status: str = "none"  # none | pending_confirmation | needs_clarification | approved
    research_status: str = "idle"
    current_graph_checkpoint: str = ""
    selected_problem_id: str | None = None
    current_workspace_view: str = "Research Chat"
    draft_theme_plan: dict[str, Any] = Field(default_factory=dict)
    doc_extraction: dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)

"""Application configuration, execution budgets, and competition profiles."""

from __future__ import annotations

from pathlib import Path
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ExecutionBudget(BaseModel):
    """Strict resource and safety limits for a single research run."""

    max_agent_instances: int = Field(default=60, ge=1, le=250)
    max_concurrent_tasks: int = Field(default=5, ge=1, le=20)
    max_replan_cycles: int = Field(default=2, ge=0, le=5)
    max_llm_calls: int = Field(default=150, ge=1, le=1000)
    token_budget: int = Field(default=300_000, ge=1_000, le=5_000_000)
    search_budget: int = Field(default=80, ge=1, le=500)
    wall_clock_timeout_sec: int = Field(default=600, ge=30, le=3600)
    discovery_max_queries: int = Field(default=0, ge=0, le=200)
    discovery_max_time_sec: float = Field(default=120.0, ge=5.0, le=600.0)
    per_provider_query_cap: int = Field(default=8, ge=1, le=50)
    min_competition_relevance: float = Field(default=0.18, ge=0.0, le=1.0)


class CompetitionProfile(BaseModel):
    """Configurable competition evaluation alignment profile."""

    profile_id: str
    name: str
    description: str
    rubric_disclaimer: str = (
        "Internal HackLens AI evaluation framework. Not an official competition scoring system."
    )
    priority_dimensions: list[str] = Field(default_factory=list)
    prototype_required: bool = True
    typical_team_size: int = 4
    typical_duration_hours: int = 36


DEFAULT_COMPETITION_PROFILES: dict[str, CompetitionProfile] = {
    "sih": CompetitionProfile(
        profile_id="sih",
        name="Smart India Hackathon (SIH)",
        description=(
            "National-level Indian government & industry problem statements. "
            "Historical SIH criteria are used only as reference unless official edition rules are fetched."
        ),
        priority_dimensions=[
            "Real-world ministry/industry impact",
            "Working prototype & deployment feasibility",
            "Scalability across Indian demographics",
            "Cost-effectiveness",
        ],
        prototype_required=True,
        typical_team_size=6,
        typical_duration_hours=36,
    ),
    "iit_nit": CompetitionProfile(
        profile_id="iit_nit",
        name="IIT / NIT Technical Hackathon",
        description="Deep-tech and algorithmic/engineering-focused university hackathons.",
        priority_dimensions=[
            "Technical depth & novelty",
            "Working live demo",
            "Architectural soundness",
            "Benchmarkable results",
        ],
        prototype_required=True,
        typical_team_size=4,
        typical_duration_hours=36,
    ),
    "corporate_startup": CompetitionProfile(
        profile_id="corporate_startup",
        name="Corporate / Startup Innovation Challenge",
        description="Industry-sponsored challenges emphasizing product-market fit and rapid integration.",
        priority_dimensions=[
            "Problem-solution fit",
            "Practical business impact",
            "Integration & API readiness",
            "Time-to-MVP",
        ],
        prototype_required=True,
        typical_team_size=4,
        typical_duration_hours=48,
    ),
    "general_india": CompetitionProfile(
        profile_id="general_india",
        name="General Indian Hackathon",
        description="Balanced profile across government, university, and platform hackathons.",
        priority_dimensions=[
            "Real-world significance",
            "Innovation opportunity",
            "Prototype feasibility",
            "Measurable outcomes",
        ],
        prototype_required=True,
        typical_team_size=4,
        typical_duration_hours=36,
    ),
}


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    openrouter_api_key: str = Field(default="", alias="OPENROUTER_API_KEY")
    openrouter_api_key_2: str = Field(default="", alias="OPENROUTER_API_KEY_2")
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1", alias="OPENROUTER_BASE_URL"
    )
    openrouter_model: str = Field(
        default="nvidia/nemotron-3-ultra-550b-a55b:free", alias="OPENROUTER_MODEL"
    )
    openrouter_fast_model: str = Field(
        default="nvidia/nemotron-3.5-lightning:free", alias="OPENROUTER_FAST_MODEL"
    )
    tavily_api_key: str = Field(default="", alias="TAVILY_API_KEY")
    hacklens_llm_model: str = Field(
        default="openai/gpt-oss-120b", alias="HACKLENS_LLM_MODEL"
    )
    hacklens_fast_model: str = Field(
        default="openai/gpt-oss-20b", alias="HACKLENS_FAST_MODEL"
    )
    groq_vision_model: str = Field(
        default="", alias="GROQ_VISION_MODEL"
    )
    hacklens_db_path: str = Field(
        default="data/hacklens.db", alias="HACKLENS_DB_PATH"
    )
    hacklens_checkpoint_db_path: str = Field(
        default="data/checkpoints.db", alias="HACKLENS_CHECKPOINT_DB_PATH"
    )
    default_batch_size: int = 50
    http_timeout_sec: float = 15.0

    def ensure_data_dirs(self) -> None:
        """Create parent directories for SQLite databases if missing."""
        Path(self.hacklens_db_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.hacklens_checkpoint_db_path).parent.mkdir(parents=True, exist_ok=True)

    @property
    def has_groq(self) -> bool:
        return bool(self.groq_api_key.strip())

    @property
    def openrouter_api_keys(self) -> list[str]:
        keys: list[str] = []
        for raw in (self.openrouter_api_key, self.openrouter_api_key_2):
            for part in raw.split(","):
                cleaned = part.strip()
                if cleaned and cleaned not in keys:
                    keys.append(cleaned)
        return keys

    @property
    def has_openrouter(self) -> bool:
        return bool(self.openrouter_api_keys)

    @property
    def has_tavily(self) -> bool:
        return bool(self.tavily_api_key.strip())


def get_settings() -> Settings:
    """Return a fresh Settings instance."""
    return Settings()

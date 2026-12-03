"""SQLite repository for HackLens AI entities and execution history."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from pydantic import TypeAdapter

from hacklens.models.domain import (
    AgentExecutionStatus,
    AgentTask,
    CompetitionProblemStatement,
    ConversationSession,
    DiscoveryRecord,
    DocumentExtractionResult,
    DynamicAgentSpec,
    EpistemicStatus,
    Evaluation,
    Evidence,
    ProblemStatement,
    RealWorldProblemOpportunity,
    RecommendationCategory,
    ReplanEvent,
    ResearchRun,
    ResearchStatus,
    RunMetrics,
    SolutionBlueprint,
    SolutionProposal,
    SourceType,
    SupportingResearchEvidence,
    TeamProfile,
    ThemeDiscoveryPlan,
    VerificationStatus,
    canonicalize_url,
    stable_record_id,
    utc_now_iso,
)

_DISCOVERY_RECORD_ADAPTER: TypeAdapter[DiscoveryRecord] = TypeAdapter(DiscoveryRecord)


SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS research_runs (
    run_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    query TEXT NOT NULL,
    hackathon_theme TEXT NOT NULL DEFAULT '',
    hackathon_description TEXT NOT NULL DEFAULT '',
    official_guidelines TEXT NOT NULL DEFAULT '',
    requested_batch_size INTEGER NOT NULL,
    competition_profile TEXT NOT NULL,
    selected_sources_json TEXT NOT NULL,
    research_status TEXT NOT NULL,
    current_stage TEXT NOT NULL,
    team_id TEXT,
    metrics_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    completed_at TEXT,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS theme_plans (
    plan_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE,
    original_ai_json TEXT NOT NULL,
    active_plan_json TEXT NOT NULL,
    is_user_modified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS document_extractions (
    extraction_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL UNIQUE,
    extraction_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS solution_blueprints (
    blueprint_id TEXT PRIMARY KEY,
    problem_id TEXT NOT NULL UNIQUE,
    run_id TEXT NOT NULL,
    blueprint_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    run_id TEXT,
    session_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS problem_statements (
    problem_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    organizer TEXT NOT NULL,
    competition TEXT NOT NULL,
    theme TEXT NOT NULL,
    source_url TEXT NOT NULL,
    is_official_source INTEGER NOT NULL,
    publication_date TEXT,
    submission_deadline TEXT,
    eligibility TEXT,
    verification_status TEXT NOT NULL,
    deduplication_key TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    screening_passed INTEGER NOT NULL DEFAULT 1,
    screening_notes TEXT NOT NULL DEFAULT '',
    theme_relevance_score REAL NOT NULL DEFAULT 0.0,
    matched_domains_json TEXT NOT NULL DEFAULT '[]',
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_problems_run ON problem_statements(run_id);
CREATE INDEX IF NOT EXISTS idx_problems_dedup ON problem_statements(deduplication_key);

CREATE TABLE IF NOT EXISTS agent_tasks (
    task_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    problem_id TEXT NOT NULL,
    agent_spec_json TEXT NOT NULL,
    role TEXT NOT NULL,
    objective TEXT NOT NULL,
    tool_permissions_json TEXT NOT NULL,
    task_status TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    is_replan INTEGER NOT NULL DEFAULT 0,
    output_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    completed_at TEXT,
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_tasks_run_problem ON agent_tasks(run_id, problem_id);

CREATE TABLE IF NOT EXISTS evidence (
    evidence_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    problem_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_date TEXT,
    retrieved_at TEXT NOT NULL,
    extracted_claim TEXT NOT NULL,
    evidence_excerpt TEXT NOT NULL,
    relevance REAL NOT NULL,
    reliability_assessment REAL NOT NULL,
    epistemic_status TEXT NOT NULL,
    dimension TEXT NOT NULL DEFAULT 'general',
    contradicts_json TEXT NOT NULL DEFAULT '[]',
    is_stale INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_evidence_run_problem ON evidence(run_id, problem_id);

CREATE TABLE IF NOT EXISTS replan_events (
    replan_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    problem_id TEXT NOT NULL,
    cycle_number INTEGER NOT NULL,
    evidence_gap TEXT NOT NULL,
    spawned_roles_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS team_profiles (
    team_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    members INTEGER NOT NULL,
    member_names_json TEXT NOT NULL,
    programming_languages_json TEXT NOT NULL,
    frameworks_json TEXT NOT NULL,
    ai_ml_experience TEXT NOT NULL,
    backend_experience TEXT NOT NULL,
    frontend_experience TEXT NOT NULL,
    mobile_experience TEXT NOT NULL,
    cloud_infra_skills_json TEXT NOT NULL,
    hardware_availability TEXT NOT NULL,
    available_dev_time_hours INTEGER NOT NULL,
    budget_inr INTEGER NOT NULL,
    external_api_availability_json TEXT NOT NULL,
    dataset_availability TEXT NOT NULL,
    previous_project_experience TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS solution_proposals (
    solution_id TEXT PRIMARY KEY,
    problem_id TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    architecture_notes TEXT NOT NULL,
    tech_stack_json TEXT NOT NULL,
    is_ai_hypothesis INTEGER NOT NULL,
    hypothesis_disclaimer TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evaluations (
    evaluation_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    problem_id TEXT NOT NULL,
    solution_id TEXT,
    problem_score REAL NOT NULL,
    solution_score REAL,
    team_score REAL NOT NULL,
    competitive_readiness_score REAL NOT NULL,
    evidence_coverage REAL NOT NULL,
    confidence REAL NOT NULL,
    recommendation TEXT NOT NULL,
    risk_summary TEXT NOT NULL,
    rejection_reasons_json TEXT NOT NULL,
    problem_breakdown_json TEXT NOT NULL,
    solution_breakdown_json TEXT NOT NULL,
    team_breakdown_json TEXT NOT NULL,
    competitive_readiness_notes_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_eval_run_problem ON evaluations(run_id, problem_id);

CREATE TABLE IF NOT EXISTS discovery_records (
    record_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    record_kind TEXT NOT NULL,
    canonical_url TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES research_runs(run_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_discovery_run_kind ON discovery_records(run_id, record_kind);
CREATE UNIQUE INDEX IF NOT EXISTS idx_discovery_run_kind_canonical
    ON discovery_records(run_id, record_kind, canonical_url);
"""


class HackLensRepository:
    """Thread-safe SQLite persistence repository for HackLens AI."""

    def __init__(self, db_path: str = "data/hacklens.db") -> None:
        self.db_path = db_path
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            # Safe migrations for existing SQLite databases
            disc_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(discovery_records)").fetchall()
            }
            if "canonical_url" not in disc_cols:
                conn.execute(
                    "ALTER TABLE discovery_records ADD COLUMN canonical_url TEXT NOT NULL DEFAULT ''"
                )
            conn.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_discovery_run_kind_canonical
                ON discovery_records(run_id, record_kind, canonical_url)
                """
            )
            run_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(research_runs)").fetchall()
            }
            for col, ddl in (
                ("hackathon_theme", "TEXT NOT NULL DEFAULT ''"),
                ("hackathon_description", "TEXT NOT NULL DEFAULT ''"),
                ("official_guidelines", "TEXT NOT NULL DEFAULT ''"),
            ):
                if col not in run_cols:
                    conn.execute(f"ALTER TABLE research_runs ADD COLUMN {col} {ddl}")

            prob_cols = {
                r["name"] for r in conn.execute("PRAGMA table_info(problem_statements)").fetchall()
            }
            for col, ddl in (
                ("theme_relevance_score", "REAL NOT NULL DEFAULT 0.0"),
                ("matched_domains_json", "TEXT NOT NULL DEFAULT '[]'"),
            ):
                if col not in prob_cols:
                    conn.execute(f"ALTER TABLE problem_statements ADD COLUMN {col} {ddl}")

    # --- Research Runs ---
    def save_run(self, run: ResearchRun, metrics: RunMetrics | None = None) -> None:
        metrics_json = (metrics or RunMetrics()).model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO research_runs (
                    run_id, user_id, query, hackathon_theme, hackathon_description,
                    official_guidelines, requested_batch_size, competition_profile,
                    selected_sources_json, research_status, current_stage, team_id,
                    metrics_json, created_at, completed_at, error_message
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    research_status = excluded.research_status,
                    current_stage = excluded.current_stage,
                    team_id = excluded.team_id,
                    metrics_json = excluded.metrics_json,
                    completed_at = excluded.completed_at,
                    error_message = excluded.error_message
                """,
                (
                    run.run_id,
                    run.user_id,
                    run.query,
                    run.hackathon_theme,
                    run.hackathon_description,
                    run.official_guidelines,
                    run.requested_batch_size,
                    run.competition_profile,
                    json.dumps(run.selected_sources),
                    run.research_status.value,
                    run.current_stage,
                    run.team_id,
                    metrics_json,
                    run.created_at,
                    run.completed_at,
                    run.error_message,
                ),
            )

    def update_run_status(
        self,
        run_id: str,
        status: ResearchStatus,
        stage: str,
        metrics: RunMetrics | None = None,
        error_message: str | None = None,
    ) -> None:
        completed_at = (
            utc_now_iso()
            if status in (ResearchStatus.COMPLETED, ResearchStatus.PARTIAL, ResearchStatus.FAILED)
            else None
        )
        with self._connect() as conn:
            if metrics is not None:
                conn.execute(
                    """
                    UPDATE research_runs
                    SET research_status = ?, current_stage = ?, metrics_json = ?,
                        completed_at = COALESCE(?, completed_at), error_message = ?
                    WHERE run_id = ?
                    """,
                    (
                        status.value,
                        stage,
                        metrics.model_dump_json(),
                        completed_at,
                        error_message,
                        run_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE research_runs
                    SET research_status = ?, current_stage = ?,
                        completed_at = COALESCE(?, completed_at), error_message = ?
                    WHERE run_id = ?
                    """,
                    (status.value, stage, completed_at, error_message, run_id),
                )

    def get_run(self, run_id: str) -> tuple[ResearchRun, RunMetrics] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM research_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        if not row:
            return None
        return self._row_to_run(row)

    def list_runs(self, limit: int = 25) -> list[tuple[ResearchRun, RunMetrics]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM research_runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_run(r) for r in rows]

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> tuple[ResearchRun, RunMetrics]:
        run = ResearchRun(
            run_id=row["run_id"],
            user_id=row["user_id"],
            query=row["query"],
            hackathon_theme=row["hackathon_theme"] if "hackathon_theme" in row.keys() else "",
            hackathon_description=row["hackathon_description"] if "hackathon_description" in row.keys() else "",
            official_guidelines=row["official_guidelines"] if "official_guidelines" in row.keys() else "",
            requested_batch_size=row["requested_batch_size"],
            competition_profile=row["competition_profile"],
            selected_sources=json.loads(row["selected_sources_json"]),
            research_status=ResearchStatus(row["research_status"]),
            current_stage=row["current_stage"],
            team_id=row["team_id"],
            created_at=row["created_at"],
            completed_at=row["completed_at"],
            error_message=row["error_message"],
        )
        metrics_data = json.loads(row["metrics_json"] or "{}")
        metrics = RunMetrics(**metrics_data) if metrics_data else RunMetrics()
        return run, metrics

    # --- Theme Plans (FR-00 Auditability) ---
    def save_theme_plan(self, plan: ThemeDiscoveryPlan) -> None:
        plan.updated_at = utc_now_iso()
        original_json = json.dumps(plan.original_ai_snapshot or plan.model_dump(exclude={"original_ai_snapshot"}))
        active_json = plan.model_dump_json()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO theme_plans (
                    plan_id, run_id, original_ai_json, active_plan_json,
                    is_user_modified, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    active_plan_json = excluded.active_plan_json,
                    is_user_modified = excluded.is_user_modified,
                    updated_at = excluded.updated_at
                """,
                (
                    plan.plan_id,
                    plan.run_id,
                    original_json,
                    active_json,
                    int(plan.is_user_modified),
                    plan.created_at,
                    plan.updated_at,
                ),
            )

    def get_theme_plan(self, run_id: str) -> ThemeDiscoveryPlan | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM theme_plans WHERE run_id = ?", (run_id,)
            ).fetchone()
        if not row:
            return None
        plan = ThemeDiscoveryPlan.model_validate_json(row["active_plan_json"])
        if not plan.original_ai_snapshot:
            plan.original_ai_snapshot = json.loads(row["original_ai_json"])
        return plan

    # --- Document Extractions (Section C Provenance) ---
    def save_document_extraction(self, extraction: DocumentExtractionResult) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO document_extractions (
                    extraction_id, run_id, extraction_json, created_at
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    extraction_json = excluded.extraction_json
                """,
                (
                    extraction.extraction_id,
                    extraction.run_id,
                    extraction.model_dump_json(),
                    extraction.created_at,
                ),
            )

    def get_document_extraction(self, run_id: str) -> DocumentExtractionResult | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM document_extractions WHERE run_id = ?", (run_id,)
            ).fetchone()
        if not row:
            return None
        return DocumentExtractionResult.model_validate_json(row["extraction_json"])

    # --- Solution Blueprints (Section 11) ---
    def save_blueprint(self, bp: SolutionBlueprint) -> None:
        bp.updated_at = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO solution_blueprints (
                    blueprint_id, problem_id, run_id, blueprint_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(problem_id) DO UPDATE SET
                    blueprint_json = excluded.blueprint_json,
                    updated_at = excluded.updated_at
                """,
                (
                    bp.blueprint_id,
                    bp.problem_id,
                    bp.run_id,
                    bp.model_dump_json(),
                    bp.created_at,
                    bp.updated_at,
                ),
            )

    def get_blueprint_by_problem(self, problem_id: str) -> SolutionBlueprint | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM solution_blueprints WHERE problem_id = ?", (problem_id,)
            ).fetchone()
        if not row:
            return None
        return SolutionBlueprint.model_validate_json(row["blueprint_json"])

    # --- Conversation Sessions ---
    def save_conversation(self, conv: ConversationSession) -> None:
        conv.updated_at = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO conversations (
                    conversation_id, run_id, session_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(conversation_id) DO UPDATE SET
                    run_id = excluded.run_id,
                    session_json = excluded.session_json,
                    updated_at = excluded.updated_at
                """,
                (
                    conv.conversation_id,
                    conv.run_id,
                    conv.model_dump_json(),
                    conv.created_at,
                    conv.updated_at,
                ),
            )

    def get_conversation(self, conversation_id: str) -> ConversationSession | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE conversation_id = ?", (conversation_id,)
            ).fetchone()
        if not row:
            return None
        return ConversationSession.model_validate_json(row["session_json"])

    def list_conversations(self, limit: int = 20) -> list[ConversationSession]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [ConversationSession.model_validate_json(r["session_json"]) for r in rows]

    # --- Problem Statements ---
    def save_problems(self, problems: list[ProblemStatement]) -> None:
        with self._connect() as conn:
            for p in problems:
                conn.execute(
                    """
                    INSERT INTO problem_statements (
                        problem_id, run_id, title, description, organizer, competition,
                        theme, source_url, is_official_source, publication_date,
                        submission_deadline, eligibility, verification_status,
                        deduplication_key, collected_at, screening_passed, screening_notes,
                        theme_relevance_score, matched_domains_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(problem_id) DO UPDATE SET
                        screening_passed = excluded.screening_passed,
                        screening_notes = excluded.screening_notes,
                        verification_status = excluded.verification_status,
                        theme_relevance_score = excluded.theme_relevance_score,
                        matched_domains_json = excluded.matched_domains_json
                    """,
                    (
                        p.problem_id,
                        p.run_id,
                        p.title,
                        p.description,
                        p.organizer,
                        p.competition,
                        p.theme,
                        p.source_url,
                        int(p.is_official_source),
                        p.publication_date,
                        p.submission_deadline,
                        p.eligibility,
                        p.verification_status.value,
                        p.deduplication_key,
                        p.collected_at,
                        int(p.screening_passed),
                        p.screening_notes,
                        p.theme_relevance_score,
                        json.dumps(p.matched_domains),
                    ),
                )

    def list_problems(self, run_id: str | None = None) -> list[ProblemStatement]:
        with self._connect() as conn:
            if run_id:
                rows = conn.execute(
                    "SELECT * FROM problem_statements WHERE run_id = ? ORDER BY collected_at DESC",
                    (run_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM problem_statements ORDER BY collected_at DESC"
                ).fetchall()
        return [self._row_to_problem(r) for r in rows]

    def get_problem(self, problem_id: str) -> ProblemStatement | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM problem_statements WHERE problem_id = ?", (problem_id,)
            ).fetchone()
        return self._row_to_problem(row) if row else None

    def save_discovery_records(
        self,
        run_id: str,
        competition_problems: list[CompetitionProblemStatement] | None = None,
        opportunities: list[RealWorldProblemOpportunity] | None = None,
        supporting_evidence: list[SupportingResearchEvidence] | None = None,
    ) -> None:
        """Persist Discovery Intelligence V3.1 typed records idempotently via canonical UPSERT."""
        candidates: list[tuple[str, str, str, str, object]] = []
        for cp in competition_problems or []:
            cp.run_id = run_id
            canon = cp.canonical_url or canonicalize_url(cp.original_source_url) or cp.deduplication_key or cp.problem_id
            cp.canonical_url = canon
            if not cp.problem_id or cp.problem_id.startswith("cps_") is False:
                cp.problem_id = stable_record_id("cps", run_id, cp.record_kind, canon, cp.deduplication_key)
            candidates.append((cp.problem_id, cp.record_kind, canon, cp.created_at, cp))
        for opp in opportunities or []:
            opp.run_id = run_id
            canon = opp.canonical_url or canonicalize_url(opp.original_source_url) or opp.deduplication_key or opp.opportunity_id
            opp.canonical_url = canon
            if not opp.opportunity_id or opp.opportunity_id.startswith("opp_") is False:
                opp.opportunity_id = stable_record_id("opp", run_id, opp.record_kind, canon, opp.deduplication_key)
            candidates.append((opp.opportunity_id, opp.record_kind, canon, opp.created_at, opp))
        for ev in supporting_evidence or []:
            ev.run_id = run_id
            canon = ev.canonical_url or canonicalize_url(ev.source_url) or ev.deduplication_key or ev.evidence_id
            ev.canonical_url = canon
            if not ev.evidence_id or ev.evidence_id.startswith("sre_") is False:
                ev.evidence_id = stable_record_id("sre", run_id, ev.record_kind, canon, ev.deduplication_key)
            candidates.append((ev.evidence_id, ev.record_kind, canon, ev.created_at, ev))

        if not candidates:
            return

        with self._connect() as conn:
            existing_rows = conn.execute(
                "SELECT record_id, record_kind, canonical_url, payload_json FROM discovery_records WHERE run_id = ?",
                (run_id,),
            ).fetchall()
            existing_by_canon = {
                (r["record_kind"], r["canonical_url"]): (r["record_id"], r["payload_json"])
                for r in existing_rows
                if r["canonical_url"]
            }

            rows_to_upsert: list[tuple[str, str, str, str, str, str]] = []
            for rec_id, kind, canon, created_at, model_obj in candidates:
                prev = existing_by_canon.get((kind, canon))
                if prev is not None:
                    prev_id, prev_json = prev
                    prev_obj = _DISCOVERY_RECORD_ADAPTER.validate_json(prev_json)
                    # Preserve existing record ID and merge provenance/links
                    if isinstance(model_obj, CompetitionProblemStatement) and isinstance(prev_obj, CompetitionProblemStatement):
                        model_obj.problem_id = prev_id
                        model_obj.additional_source_urls = list(
                            dict.fromkeys([*prev_obj.additional_source_urls, *model_obj.additional_source_urls])
                        )
                        model_obj.supporting_evidence = list(
                            dict.fromkeys([*prev_obj.supporting_evidence, *model_obj.supporting_evidence])
                        )
                    elif isinstance(model_obj, RealWorldProblemOpportunity) and isinstance(prev_obj, RealWorldProblemOpportunity):
                        model_obj.opportunity_id = prev_id
                        model_obj.additional_source_urls = list(
                            dict.fromkeys([*prev_obj.additional_source_urls, *model_obj.additional_source_urls])
                        )
                        model_obj.evidence = list(
                            dict.fromkeys([*prev_obj.evidence, *model_obj.evidence])
                        )
                    elif isinstance(model_obj, SupportingResearchEvidence) and isinstance(prev_obj, SupportingResearchEvidence):
                        model_obj.evidence_id = prev_id
                        model_obj.related_problem_ids = list(
                            dict.fromkeys([*prev_obj.related_problem_ids, *model_obj.related_problem_ids])
                        )
                    rec_id = prev_id
                    new_json = model_obj.model_dump_json()
                    if new_json == prev_json:
                        continue  # Skip unchanged record
                else:
                    new_json = model_obj.model_dump_json()

                rows_to_upsert.append((rec_id, run_id, kind, canon, new_json, created_at))

            if rows_to_upsert:
                conn.executemany(
                    """
                    INSERT INTO discovery_records (record_id, run_id, record_kind, canonical_url, payload_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(run_id, record_kind, canonical_url) DO UPDATE SET
                        payload_json = excluded.payload_json
                    """,
                    rows_to_upsert,
                )

    def list_discovery_records(
        self, run_id: str, record_kind: str | None = None
    ) -> list[DiscoveryRecord]:
        with self._connect() as conn:
            if record_kind:
                rows = conn.execute(
                    "SELECT payload_json FROM discovery_records WHERE run_id = ? AND record_kind = ? ORDER BY created_at DESC",
                    (run_id, record_kind),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT payload_json FROM discovery_records WHERE run_id = ? ORDER BY created_at DESC",
                    (run_id,),
                ).fetchall()
        return [_DISCOVERY_RECORD_ADAPTER.validate_json(r["payload_json"]) for r in rows]

    def list_competition_problem_statements(self, run_id: str) -> list[CompetitionProblemStatement]:
        return [
            r
            for r in self.list_discovery_records(run_id, "competition_problem_statement")
            if isinstance(r, CompetitionProblemStatement)
        ]

    def list_real_world_opportunities(self, run_id: str) -> list[RealWorldProblemOpportunity]:
        return [
            r
            for r in self.list_discovery_records(run_id, "real_world_opportunity")
            if isinstance(r, RealWorldProblemOpportunity)
        ]

    def list_supporting_research_evidence(self, run_id: str) -> list[SupportingResearchEvidence]:
        return [
            r
            for r in self.list_discovery_records(run_id, "supporting_research_evidence")
            if isinstance(r, SupportingResearchEvidence)
        ]

    @staticmethod
    def _row_to_problem(row: sqlite3.Row) -> ProblemStatement:
        return ProblemStatement(
            problem_id=row["problem_id"],
            run_id=row["run_id"],
            title=row["title"],
            description=row["description"],
            organizer=row["organizer"],
            competition=row["competition"],
            theme=row["theme"],
            source_url=row["source_url"],
            is_official_source=bool(row["is_official_source"]),
            publication_date=row["publication_date"],
            submission_deadline=row["submission_deadline"],
            eligibility=row["eligibility"],
            verification_status=VerificationStatus(row["verification_status"]),
            deduplication_key=row["deduplication_key"],
            collected_at=row["collected_at"],
            screening_passed=bool(row["screening_passed"]),
            screening_notes=row["screening_notes"],
            theme_relevance_score=row["theme_relevance_score"] if "theme_relevance_score" in row.keys() else 0.0,
            matched_domains=json.loads(row["matched_domains_json"]) if "matched_domains_json" in row.keys() else [],
        )

    # --- Agent Tasks ---
    def save_agent_task(self, task: AgentTask) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO agent_tasks (
                    task_id, run_id, problem_id, agent_spec_json, role, objective,
                    tool_permissions_json, task_status, retry_count, is_replan,
                    output_json, created_at, completed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    agent_spec_json = excluded.agent_spec_json,
                    task_status = excluded.task_status,
                    retry_count = excluded.retry_count,
                    output_json = excluded.output_json,
                    completed_at = excluded.completed_at
                """,
                (
                    task.task_id,
                    task.run_id,
                    task.problem_id,
                    task.agent_spec.model_dump_json(),
                    task.role,
                    task.objective,
                    json.dumps(task.tool_permissions),
                    task.task_status.value,
                    task.retry_count,
                    int(task.is_replan),
                    json.dumps(task.output),
                    task.created_at,
                    task.completed_at,
                ),
            )

    def list_agent_tasks(
        self, run_id: str, problem_id: str | None = None
    ) -> list[AgentTask]:
        with self._connect() as conn:
            if problem_id:
                rows = conn.execute(
                    "SELECT * FROM agent_tasks WHERE run_id = ? AND problem_id = ? ORDER BY created_at ASC",
                    (run_id, problem_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM agent_tasks WHERE run_id = ? ORDER BY created_at ASC",
                    (run_id,),
                ).fetchall()
        return [
            AgentTask(
                task_id=r["task_id"],
                run_id=r["run_id"],
                problem_id=r["problem_id"],
                agent_spec=DynamicAgentSpec.model_validate_json(r["agent_spec_json"]),
                role=r["role"],
                objective=r["objective"],
                tool_permissions=json.loads(r["tool_permissions_json"]),
                task_status=AgentExecutionStatus(r["task_status"]),
                retry_count=r["retry_count"],
                is_replan=bool(r["is_replan"]),
                output=json.loads(r["output_json"]),
                created_at=r["created_at"],
                completed_at=r["completed_at"],
            )
            for r in rows
        ]

    # --- Evidence ---
    def save_evidence_batch(self, items: list[Evidence]) -> None:
        with self._connect() as conn:
            for e in items:
                conn.execute(
                    """
                    INSERT INTO evidence (
                        evidence_id, run_id, problem_id, task_id, source_url, source_type,
                        source_date, retrieved_at, extracted_claim, evidence_excerpt,
                        relevance, reliability_assessment, epistemic_status, dimension,
                        contradicts_json, is_stale
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(evidence_id) DO UPDATE SET
                        contradicts_json = excluded.contradicts_json,
                        is_stale = excluded.is_stale
                    """,
                    (
                        e.evidence_id,
                        e.run_id,
                        e.problem_id,
                        e.task_id,
                        e.source_url,
                        e.source_type.value,
                        e.source_date,
                        e.retrieved_at,
                        e.extracted_claim,
                        e.evidence_excerpt,
                        e.relevance,
                        e.reliability_assessment,
                        e.epistemic_status.value,
                        e.dimension,
                        json.dumps(e.contradicts_evidence_ids),
                        int(e.is_stale),
                    ),
                )

    def list_evidence(
        self, run_id: str | None = None, problem_id: str | None = None
    ) -> list[Evidence]:
        query = "SELECT * FROM evidence WHERE 1=1"
        params: list[str] = []
        if run_id:
            query += " AND run_id = ?"
            params.append(run_id)
        if problem_id:
            query += " AND problem_id = ?"
            params.append(problem_id)
        query += " ORDER BY retrieved_at ASC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [
            Evidence(
                evidence_id=r["evidence_id"],
                run_id=r["run_id"],
                problem_id=r["problem_id"],
                task_id=r["task_id"],
                source_url=r["source_url"],
                source_type=SourceType(r["source_type"]),
                source_date=r["source_date"],
                retrieved_at=r["retrieved_at"],
                extracted_claim=r["extracted_claim"],
                evidence_excerpt=r["evidence_excerpt"],
                relevance=r["relevance"],
                reliability_assessment=r["reliability_assessment"],
                epistemic_status=EpistemicStatus(r["epistemic_status"]),
                dimension=r["dimension"],
                contradicts_evidence_ids=json.loads(r["contradicts_json"]),
                is_stale=bool(r["is_stale"]),
            )
            for r in rows
        ]

    # --- Replan Events ---
    def save_replan_event(self, event: ReplanEvent) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO replan_events (
                    replan_id, run_id, problem_id, cycle_number, evidence_gap,
                    spawned_roles_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.replan_id,
                    event.run_id,
                    event.problem_id,
                    event.cycle_number,
                    event.evidence_gap,
                    json.dumps(event.spawned_roles),
                    event.created_at,
                ),
            )

    def list_replan_events(self, run_id: str) -> list[ReplanEvent]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM replan_events WHERE run_id = ? ORDER BY created_at ASC",
                (run_id,),
            ).fetchall()
        return [
            ReplanEvent(
                replan_id=r["replan_id"],
                run_id=r["run_id"],
                problem_id=r["problem_id"],
                cycle_number=r["cycle_number"],
                evidence_gap=r["evidence_gap"],
                spawned_roles=json.loads(r["spawned_roles_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # --- Team Profiles ---
    def save_team_profile(self, team: TeamProfile) -> None:
        team.updated_at = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO team_profiles (
                    team_id, name, members, member_names_json, programming_languages_json,
                    frameworks_json, ai_ml_experience, backend_experience, frontend_experience,
                    mobile_experience, cloud_infra_skills_json, hardware_availability,
                    available_dev_time_hours, budget_inr, external_api_availability_json,
                    dataset_availability, previous_project_experience, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(team_id) DO UPDATE SET
                    name = excluded.name,
                    members = excluded.members,
                    member_names_json = excluded.member_names_json,
                    programming_languages_json = excluded.programming_languages_json,
                    frameworks_json = excluded.frameworks_json,
                    ai_ml_experience = excluded.ai_ml_experience,
                    backend_experience = excluded.backend_experience,
                    frontend_experience = excluded.frontend_experience,
                    mobile_experience = excluded.mobile_experience,
                    cloud_infra_skills_json = excluded.cloud_infra_skills_json,
                    hardware_availability = excluded.hardware_availability,
                    available_dev_time_hours = excluded.available_dev_time_hours,
                    budget_inr = excluded.budget_inr,
                    external_api_availability_json = excluded.external_api_availability_json,
                    dataset_availability = excluded.dataset_availability,
                    previous_project_experience = excluded.previous_project_experience,
                    updated_at = excluded.updated_at
                """,
                (
                    team.team_id,
                    team.name,
                    team.members,
                    json.dumps(team.member_names),
                    json.dumps(team.programming_languages),
                    json.dumps(team.frameworks),
                    team.ai_ml_experience,
                    team.backend_experience,
                    team.frontend_experience,
                    team.mobile_experience,
                    json.dumps(team.cloud_infra_skills),
                    team.hardware_availability,
                    team.available_dev_time_hours,
                    team.budget_inr,
                    json.dumps(team.external_api_availability),
                    team.dataset_availability,
                    team.previous_project_experience,
                    team.updated_at,
                ),
            )

    def list_team_profiles(self) -> list[TeamProfile]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM team_profiles ORDER BY updated_at DESC"
            ).fetchall()
        return [
            TeamProfile(
                team_id=r["team_id"],
                name=r["name"],
                members=r["members"],
                member_names=json.loads(r["member_names_json"]),
                programming_languages=json.loads(r["programming_languages_json"]),
                frameworks=json.loads(r["frameworks_json"]),
                ai_ml_experience=r["ai_ml_experience"],
                backend_experience=r["backend_experience"],
                frontend_experience=r["frontend_experience"],
                mobile_experience=r["mobile_experience"],
                cloud_infra_skills=json.loads(r["cloud_infra_skills_json"]),
                hardware_availability=r["hardware_availability"],
                available_dev_time_hours=r["available_dev_time_hours"],
                budget_inr=r["budget_inr"],
                external_api_availability=json.loads(r["external_api_availability_json"]),
                dataset_availability=r["dataset_availability"],
                previous_project_experience=r["previous_project_experience"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    # --- Solution Proposals ---
    def save_solution_proposal(self, sol: SolutionProposal) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO solution_proposals (
                    solution_id, problem_id, title, summary, architecture_notes,
                    tech_stack_json, is_ai_hypothesis, hypothesis_disclaimer, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sol.solution_id,
                    sol.problem_id,
                    sol.title,
                    sol.summary,
                    sol.architecture_notes,
                    json.dumps(sol.tech_stack),
                    int(sol.is_ai_hypothesis),
                    sol.hypothesis_disclaimer,
                    sol.created_at,
                ),
            )

    def list_solutions(self, problem_id: str | None = None) -> list[SolutionProposal]:
        with self._connect() as conn:
            if problem_id:
                rows = conn.execute(
                    "SELECT * FROM solution_proposals WHERE problem_id = ? ORDER BY created_at DESC",
                    (problem_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM solution_proposals ORDER BY created_at DESC"
                ).fetchall()
        return [
            SolutionProposal(
                solution_id=r["solution_id"],
                problem_id=r["problem_id"],
                title=r["title"],
                summary=r["summary"],
                architecture_notes=r["architecture_notes"],
                tech_stack=json.loads(r["tech_stack_json"]),
                is_ai_hypothesis=bool(r["is_ai_hypothesis"]),
                hypothesis_disclaimer=r["hypothesis_disclaimer"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # --- Evaluations ---
    def save_evaluation(self, ev: Evaluation) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO evaluations (
                    evaluation_id, run_id, problem_id, solution_id, problem_score,
                    solution_score, team_score, competitive_readiness_score,
                    evidence_coverage, confidence, recommendation, risk_summary,
                    rejection_reasons_json, problem_breakdown_json,
                    solution_breakdown_json, team_breakdown_json,
                    competitive_readiness_notes_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ev.evaluation_id,
                    ev.run_id,
                    ev.problem_id,
                    ev.solution_id,
                    ev.problem_score,
                    ev.solution_score,
                    ev.team_score,
                    ev.competitive_readiness_score,
                    ev.evidence_coverage,
                    ev.confidence,
                    ev.recommendation.value,
                    ev.risk_summary,
                    json.dumps(ev.rejection_reasons),
                    json.dumps(ev.problem_breakdown),
                    json.dumps(ev.solution_breakdown),
                    json.dumps(ev.team_breakdown),
                    json.dumps(ev.competitive_readiness_notes),
                    ev.created_at,
                ),
            )

    def list_evaluations(self, run_id: str | None = None) -> list[Evaluation]:
        with self._connect() as conn:
            if run_id:
                rows = conn.execute(
                    "SELECT * FROM evaluations WHERE run_id = ? ORDER BY problem_score DESC",
                    (run_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM evaluations ORDER BY created_at DESC"
                ).fetchall()
        return [
            Evaluation(
                evaluation_id=r["evaluation_id"],
                run_id=r["run_id"],
                problem_id=r["problem_id"],
                solution_id=r["solution_id"],
                problem_score=r["problem_score"],
                solution_score=r["solution_score"],
                team_score=r["team_score"],
                competitive_readiness_score=r["competitive_readiness_score"],
                evidence_coverage=r["evidence_coverage"],
                confidence=r["confidence"],
                recommendation=RecommendationCategory(r["recommendation"]),
                risk_summary=r["risk_summary"],
                rejection_reasons=json.loads(r["rejection_reasons_json"]),
                problem_breakdown=json.loads(r["problem_breakdown_json"]),
                solution_breakdown=json.loads(r["solution_breakdown_json"]),
                team_breakdown=json.loads(r["team_breakdown_json"]),
                competitive_readiness_notes=json.loads(r["competitive_readiness_notes_json"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    # --- Dashboard Aggregate Stats ---
    def get_dashboard_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            total_runs = conn.execute("SELECT COUNT(*) FROM research_runs").fetchone()[0]
            total_problems = conn.execute("SELECT COUNT(*) FROM problem_statements").fetchone()[0]
            total_evaluated = conn.execute(
                "SELECT COUNT(DISTINCT problem_id) FROM evaluations"
            ).fetchone()[0]
            shortlisted = conn.execute(
                """
                SELECT COUNT(DISTINCT problem_id) FROM evaluations
                WHERE recommendation IN (?, ?)
                """,
                (
                    RecommendationCategory.STRONG_CANDIDATE.value,
                    RecommendationCategory.PROMISING_CANDIDATE.value,
                ),
            ).fetchone()[0]
        return {
            "total_runs": total_runs,
            "total_problems": total_problems,
            "total_evaluated": total_evaluated,
            "shortlisted": shortlisted,
        }

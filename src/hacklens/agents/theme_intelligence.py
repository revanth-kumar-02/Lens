"""FR-00: Autonomous Hackathon Theme Intelligence Engine."""

from __future__ import annotations

import logging
import re
from pydantic import BaseModel, Field

from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import (
    DomainCoverageStat,
    DomainValidationResult,
    ProblemStatement,
    TechnicalDomain,
    ThemeDiscoveryPlan,
    ThemeInterpretation,
)
from hacklens.tools.source_registry import HACKATHON_SOURCES

logger = logging.getLogger(__name__)

_STOPWORDS = {
    "the", "and", "for", "with", "using", "from", "into", "that", "this",
    "hackathon", "hackathons", "challenge", "challenges", "india", "indian",
    "smart", "innovation", "problem", "problems", "statement", "statements",
    "system", "systems", "platform", "solution", "solutions", "build",
    "based", "driven", "powered", "next", "gen", "modern", "tech", "technology",
    "can", "you", "find", "me", "help", "give", "want", "need", "about",
    "ideas", "idea", "around", "please", "show", "looking", "participating",
    "upcoming", "related", "tell", "what", "how", "make", "some", "good",
    "best", "interesting", "project", "projects", "are", "our", "your",
}


class _LLMTechnicalDomain(BaseModel):
    name: str
    description: str = ""
    subdomains: list[str]
    technical_concepts: list[str] = Field(default_factory=list)
    keywords: list[str]
    relevance_score: float = Field(default=0.8, ge=0.1, le=1.0)
    confidence: float = Field(default=0.8, ge=0.1, le=1.0)
    search_priority: int = Field(default=2, ge=1, le=5)
    relevance_explanation: str


class _LLMThemeAnalysis(BaseModel):
    semantic_summary: str
    intended_objectives: list[str]
    technical_concepts: list[str]
    constraints: list[str]
    complexity_level: str = "moderate"
    domains: list[_LLMTechnicalDomain]
    search_strategy: str


class ThemeIntelligenceEngine:
    """Interprets hackathon themes, discovers dynamic technical domains, and manages discovery replanning."""

    def __init__(self, llm_client: BudgetedGroqClient | None = None) -> None:
        self.llm_client = llm_client

    def analyze_theme(
        self,
        theme: str,
        description: str = "",
        official_guidelines: str = "",
        competition_profile: str = "general_india",
        selected_sources: list[str] | None = None,
        search_budget: int = 40,
        run_id: str = "",
    ) -> ThemeDiscoveryPlan:
        """Semantically interpret a theme and dynamically generate a domain landscape & search plan."""
        clean_theme = theme.strip() or "Indian Civic & Applied Technology"
        sources = selected_sources or list(HACKATHON_SOURCES.keys())

        interpretation: ThemeInterpretation
        domains: list[TechnicalDomain] = []
        search_strategy = ""

        if self.llm_client and self.llm_client.is_configured:
            corrective_note = ""
            for attempt in range(2):
                try:
                    out = self.llm_client.invoke_structured(
                        _LLMThemeAnalysis,
                        system_prompt=(
                            "You are HackLens AI's Theme Intelligence Engine. "
                            "Given an EXACT resolved hackathon theme, description, and optional guidelines, "
                            "semantically interpret its objectives, technical concepts, and constraints. "
                            "Independently discover 3 to 6 distinct, non-overlapping technical domains "
                            "(NEVER use a fixed generic list and NEVER combine random filler words). "
                            "Each domain must include description, subdomains, technical_concepts, keywords, "
                            "relevance_score, confidence, and relevance_explanation."
                        ),
                        user_prompt=(
                            f"Selected Hackathon Theme: {clean_theme}\n"
                            f"Description: {description or 'Not provided'}\n"
                            f"Official Guidelines: {official_guidelines or 'Not provided'}\n"
                            f"Competition Profile: {competition_profile}\n"
                            f"Target Sources: {', '.join(sources)}"
                            f"{corrective_note}"
                        ),
                    )
                    cand_domains = [
                        TechnicalDomain(
                            name=d.name,
                            description=d.description,
                            subdomains=d.subdomains,
                            technical_concepts=d.technical_concepts,
                            keywords=d.keywords,
                            relevance_score=d.relevance_score,
                            confidence=d.confidence,
                            search_priority=d.search_priority,
                            relevance_explanation=d.relevance_explanation,
                        )
                        for d in out.domains
                    ]
                    val = self.validate_domains(clean_theme, cand_domains)
                    if val.passed or attempt == 1:
                        filtered = [d for d in cand_domains if d.name not in val.rejected_domains]
                        if filtered:
                            interpretation = ThemeInterpretation(
                                theme=clean_theme,
                                description=description,
                                official_guidelines=official_guidelines,
                                semantic_summary=out.semantic_summary,
                                intended_objectives=out.intended_objectives,
                                technical_concepts=out.technical_concepts,
                                constraints=out.constraints,
                                complexity_level=out.complexity_level,
                            )
                            domains = filtered
                            search_strategy = out.search_strategy
                            break
                    corrective_note = (
                        f"\n\nCORRECTION REQUIRED: Previous domains failed quality checks: {'; '.join(val.issues)}. "
                        "Generate semantically distinct, theme-relevant domains."
                    )
                except Exception as exc:
                    logger.warning("LLM theme analysis fallback triggered: %s", exc)
                    break

        if not domains:
            interpretation, domains, search_strategy = self._synthesize_dynamic_theme_plan(
                clean_theme, description, official_guidelines
            )

        # Final deduplication & validation gate
        final_val = self.validate_domains(clean_theme, domains)
        if final_val.rejected_domains:
            domains = [d for d in domains if d.name not in final_val.rejected_domains] or domains[:1]

        # Allocate discovery budgets & generate source-specific queries
        self._allocate_budgets_and_queries(domains, sources, search_budget)

        source_priorities = {
            sid: (1 if HACKATHON_SOURCES[sid].is_official else 2)
            for sid in sources
            if sid in HACKATHON_SOURCES
        }

        plan = ThemeDiscoveryPlan(
            run_id=run_id,
            interpretation=interpretation,
            domains=domains,
            search_strategy=search_strategy,
            source_priorities=source_priorities,
            is_user_modified=False,
        )
        # Preserve original AI-generated snapshot for HITL auditability
        plan.original_ai_snapshot = plan.model_dump(exclude={"original_ai_snapshot"})
        return plan

    @staticmethod
    def _allocate_budgets_and_queries(
        domains: list[TechnicalDomain],
        sources: list[str],
        total_budget: int,
    ) -> None:
        if not domains:
            return
        weights = [max(0.1, d.relevance_score * (6 - d.search_priority)) for d in domains]
        total_w = sum(weights) or 1.0
        usable_budget = max(len(domains), int(total_budget * 0.6))

        for dom, w in zip(domains, weights):
            dom.allocated_budget = max(1, round((w / total_w) * usable_budget))
            kw_part = " OR ".join(f'"{k}"' for k in dom.keywords[:3]) if dom.keywords else f'"{dom.name}"'
            sub_part = dom.subdomains[0] if dom.subdomains else dom.name
            source_queries: dict[str, list[str]] = {}
            for sid in sources:
                src = HACKATHON_SOURCES.get(sid)
                if not src:
                    continue
                dom_filter = f"site:{src.domains[0]}" if src.domains else ""
                q = f'{dom_filter} "{dom.name}" ({kw_part}) "problem statement"'.strip()
                q_sub = f'{src.base_queries[0]} {sub_part}'.strip() if src.base_queries else f'{dom.name} {sub_part} hackathon'
                source_queries[sid] = [q, q_sub]
            dom.source_queries = source_queries

    @staticmethod
    def _synthesize_dynamic_theme_plan(
        theme: str,
        description: str,
        guidelines: str,
    ) -> tuple[ThemeInterpretation, list[TechnicalDomain], str]:
        """Derive domains dynamically from theme & description tokens (no fixed domain roster)."""
        combined = f"{theme} {description} {guidelines}".strip()
        raw_tokens = re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", combined)
        concepts: list[str] = []
        seen: set[str] = set()
        for tok in raw_tokens:
            low = tok.lower()
            if low not in _STOPWORDS and low not in seen:
                seen.add(low)
                concepts.append(tok)

        if not concepts:
            concepts = ["Applied", "Software", "Systems"]

        # Complexity scales number of domains (3 to 6) based on distinct concepts
        num_domains = min(6, max(3, (len(concepts) + 1) // 2))
        complexity = "broad" if num_domains >= 5 else ("moderate" if num_domains == 4 else "focused")

        # Build distinct technical domain facets directly from the theme's core concepts
        facets = (
            ("Architecture & Systems", "Core system design and scalable engineering"),
            ("Data & Intelligence", "Data pipelines, modeling, and analytical inference"),
            ("Field Deployment & Integration", "Real-world integration, UX, and edge constraints"),
            ("Verification & Security", "Reliability, compliance, and validation"),
            ("Optimization & Automation", "Workflow automation and performance tuning"),
            ("Decision Support & Analytics", "Monitoring, metrics, and stakeholder tooling"),
        )
        domains: list[TechnicalDomain] = []
        for idx in range(num_domains):
            anchor = concepts[idx % len(concepts)]
            facet_name, facet_desc = facets[idx % len(facets)]
            dom_name = f"{anchor} — {facet_name}"
            subdomains = [
                f"{anchor} {facet_name.split('&')[0].strip()}",
                f"Applied {anchor} Workflows",
            ]
            keywords = list(dict.fromkeys([anchor.lower(), *(c.lower() for c in concepts[:2] if c.lower() != anchor.lower())]))
            rel_score = round(max(0.55, 0.92 - idx * 0.07), 2)
            domains.append(
                TechnicalDomain(
                    name=dom_name,
                    description=f"{facet_desc} applied to {theme}.",
                    subdomains=subdomains,
                    technical_concepts=[anchor, *concepts[:2]],
                    keywords=keywords,
                    relevance_score=rel_score,
                    confidence=0.72,
                    search_priority=min(5, 1 + idx // 2),
                    relevance_explanation=(
                        f"Derived from core theme concept '{anchor}' covering {facet_desc.lower()}."
                    ),
                )
            )

        constraints = []
        if guidelines:
            constraints.append(f"Must adhere to competition guidelines: {guidelines[:140]}")
        constraints.append("Prototype must be demonstrable within typical hackathon timeframe.")

        interpretation = ThemeInterpretation(
            theme=theme,
            description=description,
            official_guidelines=guidelines,
            semantic_summary=f"Exploration of '{theme}' focusing on {', '.join(concepts[:5])}.",
            intended_objectives=[
                f"Identify high-impact Indian hackathon problems aligned with '{theme}'.",
                f"Evaluate technical feasibility across {', '.join(concepts[:4])}.",
            ],
            technical_concepts=concepts[:10],
            constraints=constraints,
            complexity_level=complexity,
        )
        strategy = (
            f"Allocated {num_domains} dynamically derived domains ({complexity} complexity) "
            "prioritizing official Indian hackathon portals first, followed by university/platform sources."
        )
        return interpretation, domains, strategy

    @staticmethod
    def validate_domains(theme: str, domains: list[TechnicalDomain]) -> DomainValidationResult:
        """Validate domain distinctness, theme relevance, subdomains, and keyword quality."""
        issues: list[str] = []
        rejected: list[str] = []
        seen_token_sets: list[set[str]] = []

        for dom in domains:
            tokens = {
                t.lower()
                for t in re.findall(r"[A-Za-z0-9]{2,}", dom.name)
                if t.lower() not in _STOPWORDS
            }
            if not tokens:
                issues.append(f"Domain '{dom.name}' contains only filler/stopwords.")
                rejected.append(dom.name)
                continue
            if not dom.subdomains or not dom.keywords:
                issues.append(f"Domain '{dom.name}' is missing subdomains or search keywords.")
                rejected.append(dom.name)
                continue
            if dom.relevance_score < 0.35:
                issues.append(f"Domain '{dom.name}' has low relevance ({dom.relevance_score}).")
                rejected.append(dom.name)
                continue

            # Semantic distinctness check against already accepted domains
            is_dup = False
            for prev_tokens in seen_token_sets:
                jaccard = len(tokens & prev_tokens) / max(1, len(tokens | prev_tokens))
                if jaccard >= 0.70:
                    issues.append(f"Domain '{dom.name}' is a near-duplicate of an existing domain.")
                    rejected.append(dom.name)
                    is_dup = True
                    break
            if not is_dup:
                seen_token_sets.append(tokens)

        return DomainValidationResult(
            passed=len(issues) == 0,
            issues=issues,
            rejected_domains=rejected,
        )

    @staticmethod
    def score_theme_relevance(
        problem: ProblemStatement,
        plan: ThemeDiscoveryPlan,
    ) -> tuple[float, list[str]]:
        """Score how well a discovered problem statement aligns with the theme and its domains."""
        text = f"{problem.title} {problem.description}".lower()
        concept_hits = sum(
            1 for c in plan.interpretation.technical_concepts if c.lower() in text
        )
        theme_tokens = [
            t.lower()
            for t in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", plan.interpretation.theme)
            if t.lower() not in _STOPWORDS
        ]
        theme_hits = sum(1 for t in theme_tokens if t in text)

        matched_domains: list[str] = []
        for dom in plan.domains:
            dom_terms = [dom.name.lower(), *[k.lower() for k in dom.keywords], *[s.lower() for s in dom.subdomains]]
            if any(term in text for term in dom_terms if term):
                matched_domains.append(dom.name)

        concept_ratio = concept_hits / max(1, len(plan.interpretation.technical_concepts))
        theme_ratio = theme_hits / max(1, len(theme_tokens))
        domain_ratio = len(matched_domains) / max(1, len(plan.domains))

        score = min(1.0, round(0.45 * theme_ratio + 0.30 * concept_ratio + 0.25 * min(1.0, domain_ratio * 2), 3))
        return score, matched_domains

    @staticmethod
    def compute_coverage_and_replan(
        plan: ThemeDiscoveryPlan,
        problems: list[ProblemStatement],
        queries_by_domain: dict[str, int],
        results_by_domain: dict[str, int],
        remaining_search_budget: int,
    ) -> tuple[list[DomainCoverageStat], list[TechnicalDomain]]:
        """Compute domain coverage stats, deprioritize low-yield domains, and return replan domains."""
        stats: list[DomainCoverageStat] = []
        uncovered: list[TechnicalDomain] = []

        relevant_by_domain: dict[str, int] = {}
        for p in problems:
            if p.screening_passed:
                for dname in p.matched_domains:
                    relevant_by_domain[dname] = relevant_by_domain.get(dname, 0) + 1

        for dom in plan.domains:
            q_exec = queries_by_domain.get(dom.name, 0)
            res_found = results_by_domain.get(dom.name, 0)
            rel_kept = relevant_by_domain.get(dom.name, 0)
            cov_ratio = min(1.0, rel_kept / max(1, dom.allocated_budget))

            if q_exec > 0 and res_found > 0 and rel_kept == 0:
                dom.deprioritized = True
                status = "low_yield_deprioritized"
            elif rel_kept == 0:
                status = "uncovered"
                uncovered.append(dom)
            else:
                status = "covered"

            stats.append(
                DomainCoverageStat(
                    domain_name=dom.name,
                    queries_executed=q_exec,
                    results_found=res_found,
                    relevant_kept=rel_kept,
                    coverage_ratio=round(cov_ratio, 3),
                    status=status,
                )
            )

        plan.coverage_stats = stats
        if remaining_search_budget <= 0:
            return stats, []
        return stats, [d for d in uncovered if not d.deprioritized][:3]

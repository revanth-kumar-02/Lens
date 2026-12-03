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
            kw_list = [k for k in dom.keywords[:3] if k.strip()]
            kw_part = " OR ".join(f'"{k}"' for k in kw_list) if kw_list else f'"{dom.name}"'
            primary_kw = kw_list[0] if kw_list else dom.name
            sub_part = dom.subdomains[0] if dom.subdomains else dom.name
            source_queries: dict[str, list[str]] = {}
            for sid in sources:
                src = HACKATHON_SOURCES.get(sid)
                if not src:
                    continue
                if src.source_id in ("sih", "mygov") and src.domains:
                    # Selective site filter on official portals, paired with domain keywords
                    q_comp = f'site:{src.domains[0]} ({kw_part})'
                    q_broad = f'{src.name.split("(")[0].strip()} {primary_kw} problem statement'
                elif src.source_id == "iit_nit":
                    q_comp = f'("IIT" OR "NIT") hackathon {primary_kw} problem statement'
                    q_broad = f'{sub_part} university AI hackathon challenge India'
                elif src.source_id in ("unstop", "devfolio") and src.domains:
                    q_comp = f'site:{src.domains[0]} {primary_kw} hackathon track'
                    q_broad = f'{sub_part} {primary_kw} hackathon problem'
                else:
                    # Unfiltered semantic / real-world / sector queries (no restrictive site:)
                    q_comp = f'{primary_kw} real-world problem challenge AI deployment'
                    q_broad = f'{sub_part} healthcare OR finance OR enterprise AI problem'
                source_queries[sid] = [q_comp.strip(), q_broad.strip()]
            dom.source_queries = source_queries

    @staticmethod
    def generate_alternative_domain_queries(
        domain: TechnicalDomain,
        theme: str,
        existing_queries: set[str],
    ) -> list[dict[str, Any]]:
        """Generate fresh semantic, sector, and past-hackathon query formulations for uncovered domains."""
        kw = domain.keywords[0] if domain.keywords else domain.name
        sub = domain.subdomains[0] if domain.subdomains else domain.name
        candidates = [
            ("real_world_problem", f"{kw} real-world industry challenge AI bottleneck"),
            ("application_sector", f"{sub} healthcare financial compliance AI problem"),
            ("previous_hackathon", f"{kw} hackathon problem statement India winning solution"),
            ("domain_specific", f"{domain.name} {kw} technical challenge"),
            ("exact_theme", f"{theme} {kw} challenge"),
        ]
        out: list[dict[str, Any]] = []
        for strategy, q in candidates:
            norm_q = q.strip().lower()
            if norm_q in existing_queries:
                continue
            existing_queries.add(norm_q)
            out.append(
                {
                    "source_id": "semantic_replan",
                    "source_name": "Adaptive Semantic Discovery",
                    "competition": "Cross-Source Discovery",
                    "category": domain.name,
                    "domain_name": domain.name,
                    "keywords": list(domain.keywords),
                    "domains": [],
                    "strategy": strategy,
                    "query": q.strip(),
                }
            )
        return out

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
        """Score how well a discovered record aligns with the theme and its domains."""
        from hacklens.agents.discovery_classifier import evaluate_theme_relevance

        assessment = evaluate_theme_relevance(
            title=problem.title,
            description=problem.description,
            plan=plan,
            discovered_under_domain=problem.discovered_under_domain,
        )
        return assessment.theme_relevance_score, assessment.matched_domains

    @staticmethod
    def compute_coverage_and_replan(
        plan: ThemeDiscoveryPlan,
        problems: list[ProblemStatement],
        queries_by_domain: dict[str, int],
        results_by_domain: dict[str, int],
        remaining_search_budget: int,
        research_by_domain: dict[str, int] | None = None,
    ) -> tuple[list[DomainCoverageStat], list[TechnicalDomain]]:
        """Compute separated direct, cross-domain, and research coverage stats."""
        stats: list[DomainCoverageStat] = []
        uncovered: list[TechnicalDomain] = []
        research_map = research_by_domain or {}

        direct_by_domain: dict[str, int] = {}
        cross_by_domain: dict[str, int] = {}
        for p in problems:
            if not p.screening_passed:
                continue
            for dname in p.matched_domains:
                if p.discovered_under_domain and dname == p.discovered_under_domain:
                    direct_by_domain[dname] = direct_by_domain.get(dname, 0) + 1
                else:
                    cross_by_domain[dname] = cross_by_domain.get(dname, 0) + 1

        for dom in plan.domains:
            q_exec = queries_by_domain.get(dom.name, 0)
            res_found = results_by_domain.get(dom.name, 0)
            direct_kept = direct_by_domain.get(dom.name, 0)
            cross_kept = cross_by_domain.get(dom.name, 0)
            res_ev_kept = research_map.get(dom.name, 0)
            total_kept = direct_kept + cross_kept

            denom = max(1, dom.allocated_budget)
            direct_ratio = round(min(1.0, direct_kept / denom), 3) if q_exec > 0 else 0.0
            cross_ratio = round(min(1.0, cross_kept / denom), 3)
            research_ratio = round(min(1.0, res_ev_kept / denom), 3)

            stopping_reason = ""
            if q_exec == 0:
                status = "unsearched"
                stopping_reason = (
                    "Search budget exhausted before domain could be queried."
                    if remaining_search_budget <= 0
                    else "Domain awaiting scheduled query execution."
                )
                uncovered.append(dom)
            elif res_found > 0 and direct_kept == 0 and cross_kept == 0 and res_ev_kept == 0:
                dom.deprioritized = True
                status = "low_yield_deprioritized"
                stopping_reason = "Queries returned results but zero theme-relevant candidates."
            elif direct_kept == 0:
                status = "uncovered"
                stopping_reason = (
                    "Direct queries yielded no primary problem/opportunity; cross-domain/research only."
                    if (cross_kept > 0 or res_ev_kept > 0)
                    else "No relevant candidates discovered yet."
                )
                uncovered.append(dom)
            else:
                status = "covered"
                stopping_reason = "Direct domain coverage threshold satisfied."

            stats.append(
                DomainCoverageStat(
                    domain_name=dom.name,
                    queries_executed=q_exec,
                    results_found=res_found,
                    relevant_kept=total_kept,
                    coverage_ratio=direct_ratio,
                    status=status,
                    direct_queries_executed=q_exec,
                    direct_relevant_kept=direct_kept,
                    cross_domain_matches=cross_kept,
                    research_evidence_count=res_ev_kept,
                    direct_coverage_ratio=direct_ratio,
                    cross_domain_ratio=cross_ratio,
                    research_coverage_ratio=research_ratio,
                    stopping_reason=stopping_reason,
                )
            )

        plan.coverage_stats = stats
        if remaining_search_budget <= 0:
            return stats, []
        return stats, [d for d in uncovered if not d.deprioritized][:3]

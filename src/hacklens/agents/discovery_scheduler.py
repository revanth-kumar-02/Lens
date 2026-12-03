"""Three-dimensional adaptive search scheduler (Domain x Source x Strategy)."""

from __future__ import annotations

from typing import Any

from hacklens.models.domain import (
    ScheduledDiscoveryQuery,
    TechnicalDomain,
    ThemeDiscoveryPlan,
)
from hacklens.tools.source_registry import (
    HACKATHON_SOURCES,
    STRATEGY_EXPECTED_CATEGORIES,
    HackathonSource,
)


def _format_strategy_query(
    dom: TechnicalDomain,
    src: HackathonSource,
    strategy: str,
    theme: str,
) -> str:
    kw_list = [k for k in dom.keywords[:3] if k.strip()]
    primary_kw = kw_list[0] if kw_list else dom.name
    secondary_kw = kw_list[1] if len(kw_list) > 1 else (dom.subdomains[0] if dom.subdomains else dom.name)
    sub = dom.subdomains[0] if dom.subdomains else dom.name

    if strategy == "competition_problem_statements":
        if src.source_id in ("sih", "mygov") and src.domains:
            return f'site:{src.domains[0]} "{sub}" ({primary_kw} OR "{secondary_kw}")'
        if src.source_id == "iit_nit":
            return f'("IIT" OR "NIT") hackathon {primary_kw} problem statement'
        if src.domains:
            return f'site:{src.domains[0]} {primary_kw} problem statement OR track'
        return f'{primary_kw} hackathon problem statement'

    if strategy == "previous_hackathon_challenge_discovery":
        if src.domains:
            return f'site:{src.domains[0]} {sub} hackathon project OR challenge'
        return f'{primary_kw} {secondary_kw} previous hackathon challenge winning'

    if strategy == "real_world_problem_discovery":
        if src.domains and src.source_id == "mygov":
            return f'site:{src.domains[0]} {primary_kw} real-world challenge India'
        return f'{primary_kw} {secondary_kw} real-world problem gap healthcare OR finance OR enterprise'

    if strategy == "academic_research_discovery":
        return f'site:arxiv.org {primary_kw} {secondary_kw} survey OR benchmark'

    if strategy == "existing_product_solution_discovery":
        return f'{sub} {primary_kw} existing platform limitations compliance'

    if strategy == "open_source_implementation_discovery":
        return f'site:github.com {primary_kw} {secondary_kw}'

    return f'{dom.name} {primary_kw} {theme}'.strip()


def build_3d_query_pool(
    plan: ThemeDiscoveryPlan,
    selected_sources: list[str] | None = None,
    executed_queries: set[str] | None = None,
) -> list[ScheduledDiscoveryQuery]:
    """Build compatible (domain x source x strategy) query specs without exhausting one source."""
    sources = selected_sources or list(HACKATHON_SOURCES.keys())
    seen_q: set[str] = set(executed_queries or set())
    pool: list[ScheduledDiscoveryQuery] = []

    sorted_domains = sorted(
        [d for d in plan.domains if not d.deprioritized],
        key=lambda d: (d.search_priority, -d.relevance_score),
    )

    for dom in sorted_domains:
        for sid in sources:
            src = HACKATHON_SOURCES.get(sid)
            if not src:
                continue
            strategies = src.supported_strategies or ("competition_problem_statements",)
            for strat in strategies:
                q_text = _format_strategy_query(dom, src, strat, plan.interpretation.theme).strip()
                norm_q = q_text.lower()
                if not q_text or norm_q in seen_q:
                    continue
                seen_q.add(norm_q)
                base_prio = round(dom.relevance_score * (6 - dom.search_priority), 3)
                pool.append(
                    ScheduledDiscoveryQuery(
                        domain_id=dom.domain_id,
                        domain_name=dom.name,
                        source_id=src.source_id,
                        source_name=src.name,
                        competition=src.name,
                        search_strategy=strat,
                        query=q_text,
                        priority=base_prio,
                        expected_record_categories=list(
                            STRATEGY_EXPECTED_CATEGORIES.get(strat, ("supporting_research_evidence",))
                        ),
                        execution_status="pending",
                        keywords=list(dom.keywords),
                        domains=list(src.domains),
                    )
                )
    return pool


def select_next_adaptive_batch(
    pool: list[ScheduledDiscoveryQuery],
    *,
    batch_size: int,
    domain_counts: dict[str, int],
    source_counts: dict[str, int],
    strategy_counts: dict[str, int],
    category_counts: dict[str, int],
    source_yields: dict[str, float] | None = None,
    per_provider_cap: int = 8,
) -> list[ScheduledDiscoveryQuery]:
    """Select the next balanced mini-batch by dynamically scoring domain, source, strategy, and category balance."""
    sim_dom = dict(domain_counts)
    sim_src = dict(source_counts)
    sim_strat = dict(strategy_counts)
    yields = source_yields or {}
    selected: list[ScheduledDiscoveryQuery] = []
    pending = [
        q
        for q in pool
        if q.execution_status == "pending" and sim_src.get(q.source_id, 0) < per_provider_cap
    ]

    for _ in range(max(0, batch_size)):
        if not pending:
            break
        best_idx = 0
        best_score = -1e9
        for idx, q in enumerate(pending):
            if sim_src.get(q.source_id, 0) >= per_provider_cap:
                continue
            d_cnt = sim_dom.get(q.domain_name, 0)
            s_cnt = sim_src.get(q.source_id, 0)
            st_cnt = sim_strat.get(q.search_strategy, 0)

            dom_bonus = 2.6 if d_cnt == 0 else (1.0 / (1.0 + d_cnt))
            src_bonus = 2.4 if s_cnt == 0 else (1.0 / (1.0 + s_cnt * 1.4))
            strat_bonus = 2.4 if st_cnt == 0 else (1.0 / (1.0 + st_cnt * 1.4))

            cat_bonus = 0.0
            for cat in q.expected_record_categories:
                c_cnt = category_counts.get(cat, 0)
                cat_bonus = max(cat_bonus, 1.8 if c_cnt == 0 else (0.8 / (1.0 + c_cnt * 0.5)))
            if (
                "competition_problem_statement" in q.expected_record_categories
                and category_counts.get("competition_problem_statement", 0) < 50
            ):
                cat_bonus += 0.4

            yield_adj = yields.get(q.source_id, 0.5) * 0.6
            score = q.priority * 0.35 + dom_bonus + src_bonus + strat_bonus + cat_bonus + yield_adj
            if score > best_score:
                best_score = score
                best_idx = idx

        if sim_src.get(pending[best_idx].source_id, 0) >= per_provider_cap:
            break
        chosen = pending.pop(best_idx)
        chosen.priority = round(best_score, 3)
        selected.append(chosen)
        sim_dom[chosen.domain_name] = sim_dom.get(chosen.domain_name, 0) + 1
        sim_src[chosen.source_id] = sim_src.get(chosen.source_id, 0) + 1
        sim_strat[chosen.search_strategy] = sim_strat.get(chosen.search_strategy, 0) + 1

    return selected

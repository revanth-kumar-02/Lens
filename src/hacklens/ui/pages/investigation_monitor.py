"""Investigation Monitor page: dynamic agents, tasks, replanning events, and budgets."""

from __future__ import annotations

import streamlit as st

from hacklens.services.research_service import ResearchService
from hacklens.ui.components import render_page_header


def render(service: ResearchService) -> None:
    render_page_header(
        "Investigation Monitor",
        "Inspect dynamically instantiated agents, tool permissions, evidence collection, and replanning.",
        eyebrow="DYNAMIC ORCHESTRATION",
    )

    runs = service.repo.list_runs(limit=20)
    if not runs:
        st.info("No runs available yet.")
        return

    run_ids = [r.run_id for r, _ in runs]
    default_idx = 0
    if st.session_state.get("active_run_id") in run_ids:
        default_idx = run_ids.index(st.session_state["active_run_id"])

    selected_run_id = st.selectbox("Research Run", options=run_ids, index=default_idx)
    run_pair = service.repo.get_run(selected_run_id)
    if not run_pair:
        return
    run, metrics = run_pair

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Graph Stage", run.current_stage)
    m2.metric("Dynamic Agents", metrics.agents_instantiated)
    m3.metric("Tasks Done", metrics.tasks_completed)
    m4.metric("Replan Cycles", metrics.replan_cycles_used)
    m5.metric("LLM / Search", f"{metrics.llm_calls} / {metrics.search_calls}")

    if metrics.search_provider_metrics:
        with st.expander("Search Provider Health, Circuit Breakers & Observability", expanded=False):
            sp = metrics.search_provider_metrics
            st.caption(
                f"Total Requests: `{sp.get('total_requests', 0)}` · "
                f"Cache Hit Rate: `{int(sp.get('cache_hit_rate', 0) * 100)}%` · "
                f"Fallbacks Triggered: `{sp.get('fallback_count', 0)}`"
            )
            p_cols = st.columns(2)
            for idx, (pname, pinfo) in enumerate(sp.get("providers", {}).items()):
                with p_cols[idx % 2]:
                    with st.container(border=True):
                        st.markdown(f"**{pname.upper()}** · Circuit: `{pinfo.get('circuit_state', 'CLOSED')}`")
                        st.caption(
                            f"Requests: {pinfo.get('requests', 0)} · "
                            f"Success: {int(pinfo.get('success_rate', 0) * 100)}% · "
                            f"Timeouts: {int(pinfo.get('timeout_rate', 0) * 100)}% · "
                            f"Avg Latency: {pinfo.get('avg_latency_ms', 0)}ms · "
                            f"Retries: {pinfo.get('retry_count', 0)}"
                        )

    tasks = service.repo.list_agent_tasks(selected_run_id)
    replans = service.repo.list_replan_events(selected_run_id)
    evidence = service.repo.list_evidence(run_id=selected_run_id)
    theme_plan = service.repo.get_theme_plan(selected_run_id)

    tab_theme, tab_agents, tab_replans, tab_evidence = st.tabs(
        [
            "Theme & Domain Coverage",
            f"Dynamic Agents ({len(tasks)})",
            f"Replanning Events ({len(replans)})",
            f"Evidence Log ({len(evidence)})",
        ]
    )

    with tab_theme:
        if not theme_plan:
            st.info("No theme intelligence plan recorded for this run.")
        else:
            st.markdown(f"**Theme:** {theme_plan.interpretation.theme}")
            st.write(f"**Semantic Summary:** {theme_plan.interpretation.semantic_summary}")
            st.caption(
                f"Complexity: `{theme_plan.interpretation.complexity_level}` · "
                f"HITL User Modified: `{theme_plan.is_user_modified}`"
            )
            if theme_plan.coverage_stats:
                st.markdown("**Domain Coverage Statistics**")
                for stat in theme_plan.coverage_stats:
                    st.markdown(
                        f"- **{stat.domain_name}** (`{stat.status}`) — "
                        f"Queries: {stat.queries_executed}, Found: {stat.results_found}, "
                        f"Relevant Kept: {stat.relevant_kept}"
                    )

    with tab_agents:
        if not tasks:
            st.info("No dynamic agent tasks recorded for this run.")
        for t in tasks:
            replan_tag = " [REPLAN]" if t.is_replan else ""
            with st.expander(f"{t.role}{replan_tag} — {t.task_status.value.upper()} (`{t.task_id}`)"):
                st.write(f"**Problem ID:** `{t.problem_id}`")
                st.write(f"**Objective:** {t.objective}")
                st.write(f"**Permitted Tools:** `{', '.join(t.tool_permissions)}`")
                st.write(f"**Dimensions:** `{', '.join(t.agent_spec.required_research_dimensions)}`")
                if t.output:
                    st.json(t.output)

    with tab_replans:
        if not replans:
            st.info("No replanning cycles were triggered in this run.")
        for ev in replans:
            with st.container(border=True):
                st.markdown(f"**Cycle {ev.cycle_number}** · Problem `{ev.problem_id}`")
                st.write(f"**Evidence Gap:** {ev.evidence_gap}")
                st.write(f"**Spawned Roles:** {', '.join(ev.spawned_roles)}")

    with tab_evidence:
        if not evidence:
            st.info("No evidence items collected yet.")
        for ev in evidence[:50]:
            with st.container(border=True):
                st.markdown(
                    f"**[{ev.dimension}]** `{ev.epistemic_status.value}` · "
                    f"Relevance `{ev.relevance:.2f}` · Reliability `{ev.reliability_assessment:.2f}`"
                )
                st.write(ev.extracted_claim)
                st.caption(f"Source: {ev.source_url}")

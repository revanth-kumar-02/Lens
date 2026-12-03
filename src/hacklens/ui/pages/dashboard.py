"""Dashboard page: overview of runs, problems, evaluations, and recent activity."""

from __future__ import annotations

import streamlit as st

from hacklens.services.research_service import ResearchService
from hacklens.ui.components import render_kpi_card, render_page_header


def render(service: ResearchService) -> None:
    render_page_header(
        "Intelligence Overview",
        "Evidence-backed hackathon discovery, dynamic agent orchestration, and competitive readiness.",
        eyebrow="EDITORIAL INTELLIGENCE",
    )

    stats = service.repo.get_dashboard_stats()
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Discovery Runs", stats["total_runs"], "Tracked in SQLite")
    with c2:
        render_kpi_card("Problems Discovered", stats["total_problems"], "Deduplicated & normalized")
    with c3:
        render_kpi_card("Problems Evaluated", stats["total_evaluated"], "100-pt rubric scored")
    with c4:
        render_kpi_card("Shortlisted Opportunities", stats["shortlisted"], "Strong & Promising")

    settings = service.settings
    with st.expander("System & Provider Status", expanded=False):
        col_a, col_b = st.columns(2)
        col_a.write(
            f"**Groq LLM:** {'Configured' if settings.has_groq else 'Not configured (heuristic fallback active)'}"
        )
        col_b.write(
            f"**Tavily Search:** {'Configured' if settings.has_tavily else 'Not configured (DuckDuckGo fallback active)'}"
        )

    st.subheader("Recent Research Activity")
    runs = service.repo.list_runs(limit=15)
    if not runs:
        st.info("No research runs yet. Open **Discovery Studio** to launch your first investigation.")
        return

    for run, metrics in runs:
        with st.container(border=True):
            top1, top2, top3, top4 = st.columns([3, 1.5, 1.5, 1.5])
            top1.markdown(f"**{run.query or 'General Indian Hackathons'}**  \n`{run.run_id}` · Profile: `{run.competition_profile}`")
            top2.metric("Batch Target", run.requested_batch_size)
            top3.metric("Agents Spawned", metrics.agents_instantiated)
            top4.metric("Status", run.research_status.value.upper())
            st.caption(
                f"Stage: `{run.current_stage}` · LLM calls: {metrics.llm_calls} · "
                f"Search calls: {metrics.search_calls} · Elapsed: {metrics.elapsed_seconds}s · Created: {run.created_at[:19]}"
            )

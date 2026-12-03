"""Competitive Analysis page: ranked shortlist, side-by-side comparison, and report export."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from hacklens.evaluation.ranker import export_ranked_json, export_ranked_markdown
from hacklens.services.research_service import ResearchService
from hacklens.ui.components import recommendation_badge, render_page_header


def render(service: ResearchService) -> None:
    render_page_header(
        "Competitive Analysis",
        "Evidence-backed shortlist, separate scorecards, rejection rationales, and exportable reports.",
        eyebrow="FINAL RANKING & EXPORT",
    )

    runs = service.repo.list_runs(limit=20)
    if not runs:
        st.info("No completed runs to rank yet.")
        return

    run_ids = [r.run_id for r, _ in runs]
    default_idx = 0
    if st.session_state.get("active_run_id") in run_ids:
        default_idx = run_ids.index(st.session_state["active_run_id"])
    selected_run_id = st.selectbox("Research Run", options=run_ids, index=default_idx)

    problems = service.repo.list_problems(selected_run_id)
    evals = service.repo.list_evaluations(selected_run_id)
    if not evals:
        st.warning("No evaluations available for this run.")
        return

    prob_map = {p.problem_id: p for p in problems}
    ranked = sorted(evals, key=lambda e: e.competitive_readiness_score, reverse=True)

    rows = []
    for idx, ev in enumerate(ranked, start=1):
        p = prob_map.get(ev.problem_id)
        rows.append(
            {
                "Rank": idx,
                "Problem": p.title[:70] if p else ev.problem_id,
                "Competition": p.competition if p else "-",
                "Problem Score": ev.problem_score,
                "Solution Score": ev.solution_score if ev.solution_score is not None else None,
                "Team Score": ev.team_score,
                "Readiness": ev.competitive_readiness_score,
                "Confidence": f"{int(ev.confidence * 100)}%",
                "Recommendation": ev.recommendation.value,
            }
        )

    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    # Export buttons
    md_report = export_ranked_markdown(prob_map, ranked)
    json_report = export_ranked_json(prob_map, ranked)
    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "Export Markdown Report",
        data=md_report,
        file_name=f"hacklens_{selected_run_id}.md",
        mime="text/markdown",
    )
    dl2.download_button(
        "Export JSON Report",
        data=json_report,
        file_name=f"hacklens_{selected_run_id}.json",
        mime="application/json",
    )

    st.subheader("Detailed Candidate Decisions")
    for ev in ranked:
        p = prob_map.get(ev.problem_id)
        title = p.title if p else ev.problem_id
        with st.container(border=True):
            st.markdown(f"**{title}** &nbsp; {recommendation_badge(ev.recommendation)}", unsafe_allow_html=True)
            st.caption(
                f"Problem: {ev.problem_score:.1f}/100 · "
                f"Solution: {f'{ev.solution_score:.1f}/100' if ev.solution_score is not None else 'N/A'} · "
                f"Team: {ev.team_score:.1f}/100 · Coverage: {int(ev.evidence_coverage * 100)}%"
            )
            if ev.rejection_reasons:
                st.error("**Do Not Pursue / Caution Reasons:** " + " | ".join(ev.rejection_reasons))
            elif ev.risk_summary:
                st.write(f"**Risk Notes:** {ev.risk_summary}")

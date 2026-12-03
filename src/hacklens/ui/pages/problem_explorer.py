"""Problem Explorer page: inspect problem statements, provenance, evidence, and scorecards."""

from __future__ import annotations

import streamlit as st

from hacklens.services.research_service import ResearchService
from hacklens.ui.components import (
    recommendation_badge,
    render_page_header,
    render_score_bar,
    verification_badge,
)


def render(service: ResearchService) -> None:
    render_page_header(
        "Problem Explorer",
        "Inspect discovered problem statements, source provenance, supporting evidence, and rubrics.",
        eyebrow="EVIDENCE & RUBRIC AUDIT",
    )

    runs = service.repo.list_runs(limit=20)
    if not runs:
        st.info("Run discovery first to explore problem statements.")
        return

    run_ids = [r.run_id for r, _ in runs]
    default_idx = 0
    if st.session_state.get("active_run_id") in run_ids:
        default_idx = run_ids.index(st.session_state["active_run_id"])
    selected_run_id = st.selectbox("Research Run", options=run_ids, index=default_idx)

    problems = service.repo.list_problems(selected_run_id)
    if not problems:
        st.warning("No problem statements found for this run.")
        return

    evals_by_prob = {e.problem_id: e for e in service.repo.list_evaluations(selected_run_id)}
    prob_map = {p.problem_id: p for p in problems}
    selected_pid = st.selectbox(
        "Select Problem Statement",
        options=list(prob_map.keys()),
        format_func=lambda pid: f"{prob_map[pid].title[:90]} ({prob_map[pid].competition})",
    )
    prob = prob_map[selected_pid]
    ev_obj = evals_by_prob.get(selected_pid)
    evidence_list = service.repo.list_evidence(run_id=selected_run_id, problem_id=selected_pid)

    st.markdown(verification_badge(prob.verification_status), unsafe_allow_html=True)
    st.subheader(prob.title)
    st.caption(
        f"Organizer: {prob.organizer} · Competition: {prob.competition} · Theme: {prob.theme} · "
        f"Theme Relevance: {int(prob.theme_relevance_score * 100)}%"
    )
    if prob.matched_domains:
        st.caption(f"Matched Domains: {', '.join(prob.matched_domains)}")
    st.write(prob.description)
    st.markdown(f"**Original Source:** [{prob.source_url}]({prob.source_url})")

    if st.button("Generate Solution Blueprint", type="primary", key=f"bp_btn_{prob.problem_id}"):
        st.session_state["blueprint_problem_id"] = prob.problem_id
        st.session_state["nav_page"] = "Solution Blueprint"
        st.rerun()

    if ev_obj:
        st.markdown(recommendation_badge(ev_obj.recommendation), unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Problem Score", f"{ev_obj.problem_score:.1f} / 100")
        c2.metric("Team Feasibility", f"{ev_obj.team_score:.1f} / 100")
        c3.metric("Evidence Coverage", f"{int(ev_obj.evidence_coverage * 100)}%")
        c4.metric("Confidence", f"{int(ev_obj.confidence * 100)}%")

        if ev_obj.rejection_reasons:
            st.error("**Cautions / Rejection Reasons:**\n" + "\n".join(f"- {r}" for r in ev_obj.rejection_reasons))

        with st.expander("Problem Quality Scorecard Breakdown (100 Points)", expanded=True):
            for item in ev_obj.problem_breakdown:
                render_score_bar(
                    label=item["label"],
                    score=float(item["awarded_score"]),
                    weight=int(item["weight"]),
                    note=f"[{item['epistemic_status']}] {item['rationale']}",
                )

    st.subheader(f"Collected Evidence ({len(evidence_list)})")
    if not evidence_list:
        st.info("No external evidence collected for this problem.")
    for ev in evidence_list:
        with st.container(border=True):
            st.markdown(
                f"**{ev.dimension.upper()}** · `{ev.epistemic_status.value}` · "
                f"Source Type: `{ev.source_type.value}`"
            )
            st.write(ev.extracted_claim)
            if ev.evidence_excerpt:
                st.caption(f"Excerpt: \"{ev.evidence_excerpt[:300]}\"")
            st.caption(f"URL: {ev.source_url}")

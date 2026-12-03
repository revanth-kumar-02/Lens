"""Solution Validator page: submit, generate hypotheses, and compare solutions."""

from __future__ import annotations

import streamlit as st

from hacklens.evaluation.solution_validator import (
    generate_solution_hypothesis,
    validate_solution_proposal,
)
from hacklens.llm.groq_client import BudgetedGroqClient
from hacklens.models.domain import SolutionProposal
from hacklens.services.research_service import ResearchService
from hacklens.ui.components import render_page_header, render_score_bar


def render(service: ResearchService) -> None:
    render_page_header(
        "Solution Validator",
        "Submit candidate architectures, generate labeled AI hypotheses, and compare against prior art.",
        eyebrow="ARCHITECTURE & NOVELTY",
    )

    problems = service.repo.list_problems()
    if not problems:
        st.info("Discover problem statements first before validating solutions.")
        return

    prob_map = {p.problem_id: p for p in problems}
    selected_pid = st.selectbox(
        "Target Problem Statement",
        options=list(prob_map.keys()),
        format_func=lambda pid: prob_map[pid].title[:95],
    )
    prob = prob_map[selected_pid]
    evidence_list = service.repo.list_evidence(problem_id=selected_pid)
    llm_client = BudgetedGroqClient(settings=service.settings)

    col_left, col_right = st.columns([1.2, 1])

    with col_left:
        st.subheader("Submit Proposed Solution")
        with st.form("solution_submit_form"):
            sol_title = st.text_input("Solution Title")
            sol_summary = st.text_area("Solution Summary", height=100)
            sol_arch = st.text_area("Technical Architecture & Data Flow", height=100)
            sol_stack = st.text_input("Tech Stack (comma-separated)", value="Python, FastAPI, LangGraph, SQLite")
            submit_sol = st.form_submit_button("Validate Proposed Solution", type="primary")

        if submit_sol and sol_title.strip():
            sol = SolutionProposal(
                problem_id=selected_pid,
                title=sol_title.strip(),
                summary=sol_summary.strip(),
                architecture_notes=sol_arch.strip(),
                tech_stack=[s.strip() for s in sol_stack.split(",") if s.strip()],
                is_ai_hypothesis=False,
            )
            service.repo.save_solution_proposal(sol)
            score, criteria, diff_sum, rejections = validate_solution_proposal(
                prob, sol, evidence_list, llm_client=llm_client
            )
            st.session_state["last_val_result"] = (sol, score, criteria, diff_sum, rejections)

    with col_right:
        st.subheader("AI Solution Hypothesis")
        st.caption("Generated hypotheses are explicitly marked as unverified proposals, not proven innovations.")
        if st.button("Generate Preliminary Hypothesis"):
            hyp = generate_solution_hypothesis(prob, evidence_list, llm_client=llm_client)
            service.repo.save_solution_proposal(hyp)
            score, criteria, diff_sum, rejections = validate_solution_proposal(
                prob, hyp, evidence_list, llm_client=llm_client
            )
            st.session_state["last_val_result"] = (hyp, score, criteria, diff_sum, rejections)

    if "last_val_result" in st.session_state:
        sol, score, criteria, diff_sum, rejections = st.session_state["last_val_result"]
        st.divider()
        if sol.is_ai_hypothesis:
            st.warning(sol.hypothesis_disclaimer)
        st.markdown(f"### {sol.title} — Solution Score: `{score:.1f} / 100`")
        st.write(f"**Differentiation Summary:** {diff_sum}")
        if rejections:
            st.error("**Risks / Rejection Flags:**\n" + "\n".join(f"- {r}" for r in rejections))
        for c in criteria:
            render_score_bar(
                label=c.label,
                score=float(c.awarded_score),
                weight=int(c.weight),
                note=c.rationale,
            )

    existing_sols = service.repo.list_solutions(selected_pid)
    if existing_sols:
        st.subheader(f"Saved Solutions for Comparison ({len(existing_sols)})")
        for s in existing_sols:
            tag = "AI HYPOTHESIS" if s.is_ai_hypothesis else "USER PROPOSAL"
            with st.expander(f"[{tag}] {s.title}"):
                st.write(s.summary)
                st.caption(f"Stack: {', '.join(s.tech_stack)} | Architecture: {s.architecture_notes}")

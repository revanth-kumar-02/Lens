"""Section 11: Dedicated Solution Blueprint Generator workspace."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from hacklens.evaluation.blueprint_pdf import export_blueprint_pdf
from hacklens.services.research_service import ResearchService
from hacklens.ui.components import render_page_header


def render(service: ResearchService) -> None:
    render_page_header(
        "Solution Blueprint Generator",
        "Evidence-backed technical architecture, justified stack, team-adapted roadmap, and PDF export.",
        eyebrow="SECTION 11 · TECHNICAL BLUEPRINT",
    )

    problems = service.repo.list_problems()
    if not problems:
        st.info("Discover problem statements in Discovery Studio first to generate a Solution Blueprint.")
        return

    teams = service.repo.list_team_profiles()
    if not teams:
        teams = [service.ensure_default_team()]

    prob_map = {p.problem_id: p for p in problems}
    prob_ids = list(prob_map.keys())
    default_pid_idx = 0
    if st.session_state.get("blueprint_problem_id") in prob_ids:
        default_pid_idx = prob_ids.index(st.session_state["blueprint_problem_id"])

    top1, top2 = st.columns([2.2, 1.2])
    selected_pid = top1.selectbox(
        "Selected Problem Statement",
        options=prob_ids,
        index=default_pid_idx,
        format_func=lambda pid: f"{prob_map[pid].title[:85]} ({prob_map[pid].competition})",
    )
    selected_tid = top2.selectbox(
        "Target Team Profile",
        options=[t.team_id for t in teams],
        format_func=lambda tid: next((t.name for t in teams if t.team_id == tid), tid),
    )

    prob = prob_map[selected_pid]
    team = next((t for t in teams if t.team_id == selected_tid), teams[0])
    bp = service.repo.get_blueprint_by_problem(selected_pid)

    act1, act2 = st.columns([1.2, 1.0])
    gen_label = "Regenerate Full Blueprint" if bp else "Generate Solution Blueprint"
    if act1.button(gen_label, type="primary", use_container_width=True):
        with st.spinner("Researching prior art, adapting architecture to team skills, and building 8-phase roadmap..."):
            bp = service.generate_solution_blueprint(selected_pid, team_id=selected_tid)
        if bp:
            st.success("Solution Blueprint generated and saved.")

    if bp:
        pdf_bytes = export_blueprint_pdf(bp, prob, team)
        act2.download_button(
            "Download Solution Blueprint (PDF)",
            data=pdf_bytes,
            file_name=f"hacklens_blueprint_{prob.problem_id}.pdf",
            mime="application/pdf",
            use_container_width=True,
        )

    if not bp:
        st.info("Click **Generate Solution Blueprint** to create an evidence-backed implementation plan for this problem.")
        return

    st.caption(f"Team Adaptation: {bp.team_adaptation_notes}")

    # A. Problem Understanding
    with st.expander("A. Problem Understanding", expanded=True):
        st.write(bp.problem_understanding.problem_context)
        c1, c2 = st.columns(2)
        c1.markdown("**Stakeholders**\n" + "\n".join(f"- {s}" for s in bp.problem_understanding.stakeholders))
        c2.markdown("**Root Causes**\n" + "\n".join(f"- {r}" for r in bp.problem_understanding.root_causes))
        c1.markdown("**Actual Requirements**\n" + "\n".join(f"- {r}" for r in bp.problem_understanding.actual_requirements))
        c2.markdown("**Constraints & Assumptions**\n" + "\n".join(f"- {c}" for c in bp.problem_understanding.constraints_and_assumptions))
        if st.button("Regenerate Problem Understanding", key="regen_pu"):
            bp = service.regenerate_blueprint_section(bp, "problem_understanding", team_id=selected_tid)
            st.rerun()

    # B. Solution Research
    with st.expander("B. Solution Research & Evidence", expanded=True):
        r1, r2 = st.columns(2)
        r1.markdown("**Existing Products & Approaches**\n" + "\n".join(f"- {x}" for x in bp.solution_research.existing_products))
        r2.markdown("**Research Papers**\n" + "\n".join(f"- {x}" for x in bp.solution_research.research_papers))
        r1.markdown("**Open-Source Projects**\n" + "\n".join(f"- {x}" for x in bp.solution_research.open_source_projects))
        r2.markdown("**Limitations & Opportunities**\n" + "\n".join(f"- {x}" for x in bp.solution_research.limitations_and_opportunities))
        if bp.solution_research.source_links:
            st.markdown("**Source Links:** " + " | ".join(f"[{u}]({u})" for u in bp.solution_research.source_links[:8]))
        if st.button("Regenerate Solution Research", key="regen_sr"):
            bp = service.regenerate_blueprint_section(bp, "solution_research", team_id=selected_tid)
            st.rerun()

    # C. Proposed Solution
    with st.expander("C. Proposed Solution", expanded=True):
        st.markdown(f"**Recommended Solution:** {bp.proposed_solution.recommended_solution}")
        st.write(f"**How It Works:** {bp.proposed_solution.how_it_works}")
        p1, p2 = st.columns(2)
        p1.markdown("**Core Features**\n" + "\n".join(f"- {f}" for f in bp.proposed_solution.core_features))
        p2.markdown("**Key Components**\n" + "\n".join(f"- {k}" for k in bp.proposed_solution.key_components))
        st.write(f"**Suitability:** {bp.proposed_solution.suitability_rationale}")
        st.write(f"**Differentiation:** {bp.proposed_solution.differentiation}")
        if st.button("Regenerate Proposed Solution", key="regen_ps"):
            bp = service.regenerate_blueprint_section(bp, "proposed_solution", team_id=selected_tid)
            st.rerun()

    # D. System Architecture
    with st.expander("D. System Architecture & Data Flow", expanded=True):
        st.write(f"**Data Flow:** {bp.system_architecture.data_flow}")
        st.write(f"**Backend & Frontend Interactions:** {bp.system_architecture.backend_frontend_interactions}")
        st.markdown("**Architecture Diagram (Mermaid)**")
        st.code(bp.system_architecture.mermaid_diagram, language="mermaid")
        st.markdown("**Component Responsibilities**\n" + "\n".join(f"- {c}" for c in bp.system_architecture.component_responsibilities))
        st.markdown("**Database & API Design**")
        edited_db_api = st.text_area("Edit Database & API Design Notes", value=bp.database_and_api_design, height=75)
        if edited_db_api != bp.database_and_api_design:
            bp.database_and_api_design = edited_db_api
            service.repo.save_blueprint(bp)

    # E. Technology Stack
    with st.expander("E. Justified Technology Stack", expanded=True):
        stack_rows = [
            {
                "Category": t.category,
                "Technology": t.technology,
                "Responsibility": t.responsibility,
                "Justification": t.justification,
                "Alternatives": ", ".join(t.alternatives),
                "Constraints": t.constraints,
            }
            for t in bp.technology_stack
        ]
        if stack_rows:
            st.dataframe(pd.DataFrame(stack_rows), use_container_width=True, hide_index=True)

    # F. Implementation Roadmap
    with st.expander("F. Phased Implementation Roadmap", expanded=True):
        for ph in bp.implementation_roadmap:
            with st.container(border=True):
                st.markdown(f"**Phase {ph.phase_number}: {ph.phase_name}** · Effort: `{ph.estimated_effort}`")
                st.write(f"**Tasks:** {'; '.join(ph.tasks)}")
                st.caption(
                    f"Deliverables: {', '.join(ph.deliverables)} | "
                    f"Dependencies: {', '.join(ph.dependencies)} | Done: {ph.completion_criteria}"
                )

    # G. Hackathon MVP Strategy
    with st.expander("G. Hackathon MVP Strategy", expanded=True):
        st.write(f"**Minimum Viable Prototype:** {bp.mvp_strategy.minimum_viable_prototype}")
        m1, m2 = st.columns(2)
        m1.markdown("**Essential Features**\n" + "\n".join(f"- {f}" for f in bp.mvp_strategy.essential_features))
        m2.markdown("**Optional Features**\n" + "\n".join(f"- {f}" for f in bp.mvp_strategy.optional_features))
        m1.markdown("**Future Improvements**\n" + "\n".join(f"- {f}" for f in bp.mvp_strategy.future_improvements))
        m2.markdown("**Do Not Attempt Within Hackathon Time**\n" + "\n".join(f"- {f}" for f in bp.mvp_strategy.do_not_attempt))

    # H. Risks and Validation
    with st.expander("H. Risks, Testing & Demonstration Plan", expanded=True):
        st.write(f"**Testing Strategy:** {bp.risks_and_validation.testing_strategy}")
        st.write(f"**Demonstration Plan:** {bp.risks_and_validation.demonstration_plan}")
        v1, v2 = st.columns(2)
        v1.markdown("**Technical Risks**\n" + "\n".join(f"- {r}" for r in bp.risks_and_validation.technical_risks))
        v2.markdown("**Data & API Dependencies**\n" + "\n".join(f"- {r}" for r in (bp.risks_and_validation.data_availability_issues + bp.risks_and_validation.api_dependencies)))
        v1.markdown("**Security & Privacy**\n" + "\n".join(f"- {r}" for r in bp.risks_and_validation.security_privacy_concerns))
        v2.markdown("**Assumptions to Validate**\n" + "\n".join(f"- {r}" for r in bp.risks_and_validation.assumptions_to_validate))

"""Discovery Studio page: FR-00 Theme Intelligence, HITL domain review, and batch launch."""

from __future__ import annotations

import streamlit as st

from hacklens.config import DEFAULT_COMPETITION_PROFILES, ExecutionBudget
from hacklens.models.domain import TechnicalDomain, ThemeDiscoveryPlan
from hacklens.services.research_service import ResearchService
from hacklens.tools.source_registry import HACKATHON_SOURCES
from hacklens.ui.components import render_page_header


def render(service: ResearchService) -> None:
    render_page_header(
        "Discovery Studio — Theme Intelligence",
        "Enter a hackathon theme, review dynamically discovered domains (HITL), and launch discovery.",
    )

    teams = service.repo.list_team_profiles()
    if not teams:
        teams = [service.ensure_default_team()]

    with st.container(border=True):
        st.subheader("1. Hackathon Theme & Scope")
        theme = st.text_input(
            "Hackathon Theme (Primary Input)",
            value="Sustainable Precision Agriculture & Rural Climate Resilience",
            help="HackLens will semantically interpret this theme and dynamically discover technical domains.",
        )
        col_d1, col_d2 = st.columns(2)
        description = col_d1.text_area(
            "Hackathon Description (Optional)",
            height=80,
            placeholder="e.g., Focus on smallholder farmers, low-connectivity regions, and vernacular interfaces.",
        )
        guidelines = col_d2.text_area(
            "Official Competition Guidelines (Optional)",
            height=80,
            placeholder="e.g., Must use open datasets and demonstrate a working 36-hour prototype.",
        )

        c1, c2, c3 = st.columns(3)
        with c1:
            batch_size = st.slider("Target Batch Size", min_value=1, max_value=50, value=10)
        with c2:
            profile_keys = list(DEFAULT_COMPETITION_PROFILES.keys())
            profile_id = st.selectbox(
                "Competition Profile",
                options=profile_keys,
                format_func=lambda k: DEFAULT_COMPETITION_PROFILES[k].name,
            )
        with c3:
            team_id = st.selectbox(
                "Team Profile",
                options=[t.team_id for t in teams],
                format_func=lambda tid: next((t.name for t in teams if t.team_id == tid), tid),
            )

        source_ids = list(HACKATHON_SOURCES.keys())
        selected_sources = st.multiselect(
            "Hackathon Sources",
            options=source_ids,
            default=["sih", "mygov", "unstop", "devfolio"],
            format_func=lambda sid: HACKATHON_SOURCES[sid].name,
        )

        generate_hypotheses = st.checkbox(
            "Generate preliminary AI solution hypotheses (clearly labeled as unverified proposals)",
            value=True,
        )

        with st.expander("Execution Budgets & Concurrency Controls"):
            b1, b2, b3, b4 = st.columns(4)
            max_agents = b1.number_input("Max Agents", min_value=5, max_value=200, value=40)
            max_conc = b2.number_input("Max Concurrency", min_value=1, max_value=12, value=4)
            max_replans = b3.number_input("Max Replan Cycles", min_value=0, max_value=4, value=1)
            search_budget = b4.number_input("Search Budget", min_value=5, max_value=250, value=40)

        col_btn1, col_btn2 = st.columns(2)
        preview_clicked = col_btn1.button("Analyze Theme & Preview Domains (HITL)")
        launch_clicked = col_btn2.button("Launch Discovery & Investigation", type="primary")

    if preview_clicked:
        with st.spinner("Interpreting theme and discovering technical domains..."):
            plan = service.generate_theme_plan(
                theme=theme,
                description=description,
                official_guidelines=guidelines,
                competition_profile=profile_id,
                selected_sources=selected_sources,
                search_budget=int(search_budget),
            )
            st.session_state["draft_theme_plan"] = plan.model_dump()

    # Human-in-the-Loop (HITL) Review & Modification Panel
    approved_plan: ThemeDiscoveryPlan | None = None
    if "draft_theme_plan" in st.session_state:
        draft = ThemeDiscoveryPlan.model_validate(st.session_state["draft_theme_plan"])
        with st.expander("2. Human-in-the-Loop Theme & Domain Review", expanded=True):
            st.caption(
                "Original AI interpretation is preserved in the audit trail even if you modify domains below."
            )
            edited_summary = st.text_area(
                "Semantic Interpretation",
                value=draft.interpretation.semantic_summary,
                height=70,
            )
            st.write(f"**Technical Concepts:** {', '.join(draft.interpretation.technical_concepts)}")
            st.write(f"**Search Strategy:** {draft.search_strategy}")

            updated_domains: list[TechnicalDomain] = []
            for idx, dom in enumerate(draft.domains):
                with st.container(border=True):
                    dc1, dc2, dc3 = st.columns([2.5, 1, 1])
                    d_name = dc1.text_input(f"Domain #{idx + 1}", value=dom.name, key=f"dom_name_{idx}")
                    d_prio = dc2.number_input("Priority", min_value=1, max_value=5, value=dom.search_priority, key=f"dom_prio_{idx}")
                    d_keep = dc3.checkbox("Include", value=True, key=f"dom_keep_{idx}")
                    d_kw = st.text_input(
                        "Keywords (comma-separated)",
                        value=", ".join(dom.keywords),
                        key=f"dom_kw_{idx}",
                    )
                    st.caption(f"Relevance: {dom.relevance_score:.2f} · Budget: {dom.allocated_budget} queries · {dom.relevance_explanation}")
                    if d_keep and d_name.strip():
                        dom.name = d_name.strip()
                        dom.search_priority = int(d_prio)
                        dom.keywords = [k.strip() for k in d_kw.split(",") if k.strip()]
                        updated_domains.append(dom)

            new_dom_name = st.text_input("Add Custom Domain (Optional)", placeholder="e.g., Edge IoT Soil Telemetry")
            if new_dom_name.strip():
                updated_domains.append(
                    TechnicalDomain(
                        name=new_dom_name.strip(),
                        keywords=[new_dom_name.strip().lower()],
                        relevance_score=0.85,
                        search_priority=1,
                        relevance_explanation="User-added domain during HITL review.",
                        is_newly_discovered=True,
                    )
                )

            if (
                edited_summary != draft.interpretation.semantic_summary
                or len(updated_domains) != len(draft.domains)
                or new_dom_name.strip()
            ):
                draft.is_user_modified = True
            draft.interpretation.semantic_summary = edited_summary
            draft.domains = updated_domains
            approved_plan = draft

    if launch_clicked:
        budget = ExecutionBudget(
            max_agent_instances=int(max_agents),
            max_concurrent_tasks=int(max_conc),
            max_replan_cycles=int(max_replans),
            search_budget=int(search_budget),
        )
        with st.spinner("Running Theme Intelligence, parallel discovery, dynamic agents, and evaluation..."):
            run = service.start_research_run(
                query=theme,
                hackathon_theme=theme,
                hackathon_description=description,
                official_guidelines=guidelines,
                requested_batch_size=int(batch_size),
                competition_profile=profile_id,
                selected_sources=selected_sources,
                team_id=team_id,
                generate_hypotheses=generate_hypotheses,
                budget=budget,
                approved_theme_plan=approved_plan,
            )
        st.session_state["active_run_id"] = run.run_id
        st.success(f"Run `{run.run_id}` finished with status: **{run.research_status.value}**")
        if run.error_message:
            st.warning(f"Note: {run.error_message}")

    runs = service.repo.list_runs(limit=10)
    if runs:
        st.subheader("Resume or Select Existing Run")
        run_ids = [r.run_id for r, _ in runs]
        chosen = st.selectbox("Select Run", options=run_ids)
        col_r1, col_r2 = st.columns(2)
        if col_r1.button("Set as Active Run"):
            st.session_state["active_run_id"] = chosen
            st.info(f"Active run set to `{chosen}`.")
        if col_r2.button("Resume from Checkpoint"):
            with st.spinner("Resuming run from SQLite checkpoint..."):
                resumed = service.resume_run(chosen)
            if resumed:
                st.success(f"Run `{resumed.run_id}` status: {resumed.research_status.value}")

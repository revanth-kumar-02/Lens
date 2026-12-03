"""HackLens AI — Streamlit Entrypoint (Stitch Editorial Redesign)."""

from __future__ import annotations

import streamlit as st

from hacklens.services.research_service import ResearchService
from hacklens.ui.pages import (
    competitive_analysis,
    dashboard,
    discovery_studio,
    investigation_monitor,
    problem_explorer,
    solution_blueprint,
    solution_validator,
    team_profile,
)
from hacklens.ui.styles import inject_styles

st.set_page_config(
    page_title="HackLens AI — Intelligence Platform",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_styles()


@st.cache_resource
def get_service() -> ResearchService:
    return ResearchService()


service = get_service()

with st.sidebar:
    st.markdown(
        """
        <div style="padding-bottom:0.65rem;border-bottom:1px solid #E2D9CE;margin-bottom:0.75rem;">
            <div style="font-family:'Crimson Pro',serif;font-size:1.55rem;font-weight:600;color:#1F1B15;line-height:1.1;">
                HackLens AI
            </div>
            <div style="font-family:'Source Code Pro',monospace;font-size:0.68rem;letter-spacing:0.08em;color:#A13A15;margin-top:0.2rem;">
                DISCOVER · INVESTIGATE · VALIDATE
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    nav_options = [
        "Intelligence Overview",
        "Discovery Studio",
        "Investigation Monitor",
        "Problem Explorer",
        "Solution Blueprint",
        "Solution Validator",
        "Team Profile",
        "Competitive Analysis",
    ]
    default_nav = st.session_state.pop("nav_page", None)
    default_idx = nav_options.index(default_nav) if default_nav in nav_options else 0
    page = st.radio(
        "Navigation",
        options=nav_options,
        index=default_idx,
        label_visibility="collapsed",
    )
    st.divider()
    st.caption(
        "Internal HackLens evaluation framework. Not an official competition scoring system."
    )

if page == "Intelligence Overview":
    dashboard.render(service)
elif page == "Discovery Studio":
    discovery_studio.render(service)
elif page == "Investigation Monitor":
    investigation_monitor.render(service)
elif page == "Problem Explorer":
    problem_explorer.render(service)
elif page == "Solution Blueprint":
    solution_blueprint.render(service)
elif page == "Solution Validator":
    solution_validator.render(service)
elif page == "Team Profile":
    team_profile.render(service)
elif page == "Competitive Analysis":
    competitive_analysis.render(service)

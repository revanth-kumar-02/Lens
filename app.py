"""HackLens AI — Streamlit Entrypoint."""

from __future__ import annotations

import streamlit as st

from hacklens.services.research_service import ResearchService
from hacklens.ui.pages import (
    competitive_analysis,
    dashboard,
    discovery_studio,
    investigation_monitor,
    problem_explorer,
    solution_validator,
    team_profile,
)
from hacklens.ui.styles import inject_styles

st.set_page_config(
    page_title="HackLens AI — Hackathon Intelligence",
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
    st.markdown("### HACKLENS AI")
    st.caption("Discover. Investigate. Validate. Compete.")
    st.divider()
    page = st.radio(
        "Navigation",
        options=[
            "Dashboard",
            "Discovery Studio",
            "Investigation Monitor",
            "Problem Explorer",
            "Solution Validator",
            "Team Profile",
            "Competitive Analysis",
        ],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption("Internal evaluation framework — not an official competition scoring system.")

if page == "Dashboard":
    dashboard.render(service)
elif page == "Discovery Studio":
    discovery_studio.render(service)
elif page == "Investigation Monitor":
    investigation_monitor.render(service)
elif page == "Problem Explorer":
    problem_explorer.render(service)
elif page == "Solution Validator":
    solution_validator.render(service)
elif page == "Team Profile":
    team_profile.render(service)
elif page == "Competitive Analysis":
    competitive_analysis.render(service)

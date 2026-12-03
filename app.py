"""HackLens AI — Conversation-First Streamlit Entrypoint."""

from __future__ import annotations

import streamlit as st

from hacklens.models.domain import ConversationSession
from hacklens.services.research_service import ResearchService
from hacklens.ui.pages import (
    chat_assistant,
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
    page_title="HackLens AI — Research Assistant",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_styles()


@st.cache_resource
def get_service() -> ResearchService:
    return ResearchService()


service = get_service()


def _get_or_create_conversation() -> ConversationSession:
    cid = st.session_state.get("active_conversation_id")
    if cid:
        loaded = service.repo.get_conversation(cid)
        if loaded:
            return loaded
    conv = ConversationSession()
    service.repo.save_conversation(conv)
    st.session_state["active_conversation_id"] = conv.conversation_id
    return conv


conv = _get_or_create_conversation()
has_active_workspace = bool(conv.run_id or st.session_state.get("active_run_id"))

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

    if st.button("+ New Conversation", use_container_width=True):
        fresh = ConversationSession()
        service.repo.save_conversation(fresh)
        st.session_state["active_conversation_id"] = fresh.conversation_id
        st.session_state.pop("active_run_id", None)
        st.session_state["nav_page"] = "Research Chat"
        st.rerun()

    # State B: Reveal full workspace navigation once a research run exists
    if has_active_workspace:
        nav_options = [
            "Research Chat",
            "Intelligence Overview",
            "Discovery Results",
            "Investigation Monitor",
            "Problem Explorer",
            "Solution Validator",
            "Solution Blueprint",
            "Team Profile",
            "Competitive Analysis",
        ]
        default_nav = st.session_state.pop("nav_page", None) or conv.current_workspace_view
        default_idx = nav_options.index(default_nav) if default_nav in nav_options else 0
        page = st.radio(
            "Workspace",
            options=nav_options,
            index=default_idx,
            label_visibility="collapsed",
        )
        if page != conv.current_workspace_view:
            conv.current_workspace_view = page
            service.repo.save_conversation(conv)
    else:
        # State A: Initial conversation — hide full research navigation
        page = "Research Chat"

    # Recent conversations selector (only non-empty or run-linked sessions)
    recent_convs = [
        rc
        for rc in service.repo.list_conversations(limit=10)
        if rc.conversation_id != conv.conversation_id and (rc.messages or rc.run_id)
    ]
    if recent_convs:
        st.divider()
        st.caption("Recent Conversations")
        for rc in recent_convs[:6]:
            if st.button(rc.title[:28], key=f"sw_{rc.conversation_id}", use_container_width=True):
                st.session_state["active_conversation_id"] = rc.conversation_id
                if rc.run_id:
                    st.session_state["active_run_id"] = rc.run_id
                else:
                    st.session_state.pop("active_run_id", None)
                st.session_state["nav_page"] = "Research Chat"
                st.rerun()

    st.divider()
    st.caption("Internal HackLens evaluation framework. Not an official competition scoring system.")

if page == "Research Chat":
    chat_assistant.render(service, conv)
elif page == "Intelligence Overview":
    dashboard.render(service)
elif page == "Discovery Results":
    discovery_studio.render(service)
elif page == "Investigation Monitor":
    investigation_monitor.render(service)
elif page == "Problem Explorer":
    problem_explorer.render(service)
elif page == "Solution Validator":
    solution_validator.render(service)
elif page == "Solution Blueprint":
    solution_blueprint.render(service)
elif page == "Team Profile":
    team_profile.render(service)
elif page == "Competitive Analysis":
    competitive_analysis.render(service)

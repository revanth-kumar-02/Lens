"""Team Profile page: configure team skills, constraints, hardware, and budgets."""

from __future__ import annotations

import streamlit as st

from hacklens.models.domain import TeamProfile
from hacklens.services.research_service import ResearchService
from hacklens.ui.components import render_page_header


def render(service: ResearchService) -> None:
    render_page_header(
        "Team Profile",
        "Configure team skills, time, budget, hardware, and APIs for feasibility scoring.",
        eyebrow="CAPABILITY MATRIX",
    )

    teams = service.repo.list_team_profiles()
    current = teams[0] if teams else service.ensure_default_team()

    exp_levels = ["None", "Beginner", "Intermediate", "Advanced", "Expert"]

    with st.form("team_profile_form"):
        name = st.text_input("Team Name", value=current.name)
        c1, c2, c3 = st.columns(3)
        members = c1.number_input("Members", min_value=1, max_value=20, value=current.members)
        dev_hours = c2.number_input(
            "Available Dev Time (hours)", min_value=4, max_value=1000, value=current.available_dev_time_hours
        )
        budget_inr = c3.number_input("Budget (INR)", min_value=0, max_value=1_000_000, value=current.budget_inr)

        langs = st.text_input(
            "Programming Languages (comma-separated)",
            value=", ".join(current.programming_languages),
        )
        frameworks = st.text_input(
            "Frameworks (comma-separated)",
            value=", ".join(current.frameworks),
        )
        cloud_skills = st.text_input(
            "Cloud & Infrastructure Skills (comma-separated)",
            value=", ".join(current.cloud_infra_skills),
        )

        e1, e2, e3, e4 = st.columns(4)
        ai_exp = e1.selectbox("AI/ML Experience", exp_levels, index=exp_levels.index(current.ai_ml_experience) if current.ai_ml_experience in exp_levels else 2)
        be_exp = e2.selectbox("Backend Experience", exp_levels, index=exp_levels.index(current.backend_experience) if current.backend_experience in exp_levels else 2)
        fe_exp = e3.selectbox("Frontend Experience", exp_levels, index=exp_levels.index(current.frontend_experience) if current.frontend_experience in exp_levels else 2)
        mob_exp = e4.selectbox("Mobile Experience", exp_levels, index=exp_levels.index(current.mobile_experience) if current.mobile_experience in exp_levels else 1)

        hardware = st.text_input("Hardware Availability", value=current.hardware_availability)
        apis = st.text_input(
            "External API Availability (comma-separated)",
            value=", ".join(current.external_api_availability),
        )
        datasets = st.text_input("Dataset Availability", value=current.dataset_availability)
        prev_exp = st.text_area("Previous Project Experience", value=current.previous_project_experience)

        saved = st.form_submit_button("Save Team Profile", type="primary")

    if saved:
        updated = TeamProfile(
            team_id=current.team_id,
            name=name.strip() or "Hackathon Team",
            members=int(members),
            programming_languages=[x.strip() for x in langs.split(",") if x.strip()],
            frameworks=[x.strip() for x in frameworks.split(",") if x.strip()],
            ai_ml_experience=ai_exp,
            backend_experience=be_exp,
            frontend_experience=fe_exp,
            mobile_experience=mob_exp,
            cloud_infra_skills=[x.strip() for x in cloud_skills.split(",") if x.strip()],
            hardware_availability=hardware.strip(),
            available_dev_time_hours=int(dev_hours),
            budget_inr=int(budget_inr),
            external_api_availability=[x.strip() for x in apis.split(",") if x.strip()],
            dataset_availability=datasets.strip(),
            previous_project_experience=prev_exp.strip(),
        )
        service.repo.save_team_profile(updated)
        st.success(f"Team profile '{updated.name}' saved.")

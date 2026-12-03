"""Discovery Studio page: Manual Input + Document Intelligence + Theme Verification."""

from __future__ import annotations

import streamlit as st

from hacklens.agents.document_intelligence import UploadedFilePayload
from hacklens.config import DEFAULT_COMPETITION_PROFILES, ExecutionBudget
from hacklens.models.domain import DocumentExtractionResult, ThemeDiscoveryPlan
from hacklens.services.research_service import ResearchService
from hacklens.tools.source_registry import HACKATHON_SOURCES
from hacklens.ui.components import render_page_header


def _confidence_badge(conf: float) -> str:
    if conf >= 0.75:
        return f'<span class="hl-badge hl-badge-strong">CONFIDENCE {int(conf * 100)}%</span>'
    if conf >= 0.45:
        return f'<span class="hl-badge hl-badge-investigate">CONFIDENCE {int(conf * 100)}%</span>'
    return f'<span class="hl-badge hl-badge-reject">LOW CONFIDENCE {int(conf * 100)}% — CLARIFY</span>'


def render(service: ResearchService) -> None:
    render_page_header(
        "Discovery Studio",
        "Provide hackathon context manually or upload posters, screenshots, and official PDFs for AI extraction.",
        eyebrow="MANUAL ENTRY · DOCUMENT INTELLIGENCE",
    )

    teams = service.repo.list_team_profiles()
    if not teams:
        teams = [service.ensure_default_team()]

    if "studio_attachments" not in st.session_state:
        st.session_state["studio_attachments"] = {}  # filename -> UploadedFilePayload

    col_manual, col_upload = st.columns([1.15, 1.0], gap="large")

    # --- A. Manual Entry ---
    with col_manual:
        with st.container(border=True):
            st.markdown("#### A. Manual Entry")
            st.caption("Enter competition details directly, or pair with uploaded materials to cross-verify.")
            manual_name = st.text_input(
                "Hackathon Name (Optional)",
                placeholder="e.g., Smart India Hackathon 2026",
            )
            manual_theme = st.text_input(
                "Hackathon Theme",
                value="Sustainable Precision Agriculture & Rural Climate Resilience",
                help="Core theme or problem focus. Leave blank if relying solely on uploaded materials.",
            )
            manual_desc = st.text_area(
                "Competition Description (Optional)",
                height=78,
                placeholder="Scope, target beneficiaries, or technical focus...",
            )
            manual_guidelines = st.text_area(
                "Competition Guidelines (Optional)",
                height=78,
                placeholder="Eligibility, prototype rules, open-data requirements...",
            )

            mc1, mc2 = st.columns(2)
            batch_size = mc1.slider("Target Problem Statements", min_value=1, max_value=50, value=10)
            profile_keys = list(DEFAULT_COMPETITION_PROFILES.keys())
            profile_id = mc2.selectbox(
                "Competition Profile",
                options=profile_keys,
                format_func=lambda k: DEFAULT_COMPETITION_PROFILES[k].name,
            )

            mc3, mc4 = st.columns(2)
            team_id = mc3.selectbox(
                "Team Profile",
                options=[t.team_id for t in teams],
                format_func=lambda tid: next((t.name for t in teams if t.team_id == tid), tid),
            )
            selected_sources = mc4.multiselect(
                "Indian Hackathon Sources",
                options=list(HACKATHON_SOURCES.keys()),
                default=["sih", "mygov", "unstop", "devfolio"],
                format_func=lambda sid: HACKATHON_SOURCES[sid].name,
            )

            generate_hypotheses = st.checkbox(
                "Generate preliminary AI solution hypotheses (marked as unverified proposals)",
                value=True,
            )

            with st.expander("Execution Budgets & Concurrency"):
                b1, b2, b3, b4 = st.columns(4)
                max_agents = b1.number_input("Max Agents", min_value=5, max_value=200, value=40)
                max_conc = b2.number_input("Concurrency", min_value=1, max_value=12, value=4)
                max_replans = b3.number_input("Replans", min_value=0, max_value=4, value=1)
                search_budget = b4.number_input("Search Cap", min_value=5, max_value=250, value=40)

    # --- B. Upload Hackathon Materials ---
    with col_upload:
        with st.container(border=True):
            st.markdown("#### B. Upload Hackathon Materials")
            st.caption(
                "Drag and drop posters, announcement screenshots, or official PDFs (PNG, JPG, WEBP, PDF)."
            )
            uploaded_files = st.file_uploader(
                "Upload Posters, Screenshots, or Guidelines",
                type=["png", "jpg", "jpeg", "webp", "pdf"],
                accept_multiple_files=True,
                key=f"uploader_{st.session_state.get('uploader_nonce', 0)}",
            )

            if uploaded_files:
                for uf in uploaded_files:
                    st.session_state["studio_attachments"][uf.name] = UploadedFilePayload(
                        filename=uf.name,
                        mime_type=uf.type or "application/octet-stream",
                        data=uf.getvalue(),
                    )

            attachments: dict[str, UploadedFilePayload] = st.session_state["studio_attachments"]
            if attachments:
                st.markdown(f"**Attached Materials ({len(attachments)})**")
                to_remove: list[str] = []
                for fname, payload in attachments.items():
                    with st.container(border=True):
                        p1, p2 = st.columns([3.2, 1])
                        size_kb = max(1, payload.size_bytes // 1024)
                        p1.markdown(f"**{fname}**  \n`{payload.mime_type}` · `{size_kb} KB`")
                        if p2.button("Remove", key=f"rm_{fname}"):
                            to_remove.append(fname)
                        if payload.mime_type.startswith("image/"):
                            st.image(payload.data, use_container_width=True)
                if to_remove:
                    for fname in to_remove:
                        attachments.pop(fname, None)
                    st.rerun()

                analyze_docs = st.button("Analyze Uploaded Materials", type="primary", use_container_width=True)
                if analyze_docs:
                    with st.spinner("Running OCR, Vision, and PDF Document Intelligence..."):
                        doc_res = service.analyze_uploaded_materials(
                            files=list(attachments.values()),
                            manual_name=manual_name,
                            manual_theme=manual_theme,
                        )
                        st.session_state["doc_extraction"] = doc_res.model_dump()
                        # Prepare initial theme interpretation if confident
                        resolved_theme = doc_res.official_theme or manual_theme
                        if resolved_theme.strip():
                            plan = service.generate_theme_plan(
                                theme=resolved_theme,
                                description=manual_desc or "\n".join(doc_res.problem_descriptions[:2]),
                                official_guidelines=manual_guidelines or "\n".join(doc_res.important_constraints[:3]),
                                competition_profile=profile_id,
                                selected_sources=selected_sources,
                                search_budget=int(search_budget),
                            )
                            st.session_state["draft_theme_plan"] = plan.model_dump()
            else:
                st.info("No materials attached yet. Upload a poster/PDF or proceed with manual entry.")

    st.divider()
    review_btn = st.button("Review & Verify Theme Interpretation", type="primary")
    if review_btn:
        doc_dict = st.session_state.get("doc_extraction")
        doc_obj = DocumentExtractionResult.model_validate(doc_dict) if doc_dict else None
        effective_theme = manual_theme.strip() or (doc_obj.official_theme if doc_obj and doc_obj.official_theme else "")
        if not effective_theme:
            st.error("Please enter a Hackathon Theme or upload materials containing an identifiable theme.")
        else:
            with st.spinner("Generating dynamic theme interpretation & domain landscape..."):
                plan = service.generate_theme_plan(
                    theme=effective_theme,
                    description=manual_desc,
                    official_guidelines=manual_guidelines,
                    competition_profile=profile_id,
                    selected_sources=selected_sources,
                    search_budget=int(search_budget),
                )
                st.session_state["draft_theme_plan"] = plan.model_dump()

    # --- C & D. Theme Interpretation & Verification Screen ---
    doc_dict = st.session_state.get("doc_extraction")
    draft_dict = st.session_state.get("draft_theme_plan")

    if doc_dict or draft_dict:
        doc_res = DocumentExtractionResult.model_validate(doc_dict) if doc_dict else None
        draft = ThemeDiscoveryPlan.model_validate(draft_dict) if draft_dict else None

        with st.container(border=True):
            st.markdown("#### C & D. Theme Interpretation & Verification")

            if doc_res:
                st.markdown(_confidence_badge(doc_res.extraction_confidence), unsafe_allow_html=True)
                if doc_res.needs_clarification:
                    st.warning(doc_res.clarification_prompt)

                # Highlight discrepancies between manual entry & uploaded materials
                if doc_res.discrepancies:
                    st.error("**Discrepancy Detected between Manual Input and Uploaded Materials:**")
                    for disc in doc_res.discrepancies:
                        st.markdown(
                            f"- **{disc.field}**: Manual = `{disc.manual_value}` vs. Document = `{disc.document_value}`"
                        )
                    choice = st.radio(
                        "Resolve Theme Discrepancy",
                        options=["Keep Manual Theme", "Use Extracted Document Theme", "Custom Theme Below"],
                        horizontal=True,
                    )
                    if choice == "Use Extracted Document Theme" and doc_res.official_theme and draft:
                        draft.interpretation.theme = doc_res.official_theme
                        draft.is_user_modified = True

            # Side-by-side provenance comparison
            c_orig, c_ext, c_ai = st.columns(3)
            c_orig.markdown(f"**User-Entered Theme**  \n{manual_theme.strip() or '—'}")
            c_ext.markdown(
                f"**Extracted Document Theme**  \n{(doc_res.official_theme if doc_res and doc_res.official_theme else '—')}"
            )
            c_ai.markdown(
                f"**AI Interpreted Theme**  \n{(draft.interpretation.theme if draft else '—')}"
            )

            # Editable verified fields (correct misspellings / refine)
            verified_theme = st.text_input(
                "Confirmed Hackathon Theme",
                value=(draft.interpretation.theme if draft else (doc_res.official_theme if doc_res and doc_res.official_theme else manual_theme)),
            )

            if doc_res:
                e1, e2, e3 = st.columns(3)
                ext_name = e1.text_input("Hackathon Name", value=doc_res.hackathon_name or manual_name or "")
                ext_org = e2.text_input("Organizer", value=doc_res.organizer or "")
                ext_deadline = e3.text_input("Submission Deadline", value=doc_res.submission_deadline or "")
                doc_res.hackathon_name = ext_name or None
                doc_res.organizer = ext_org or None
                doc_res.submission_deadline = ext_deadline or None

                if doc_res.extracted_fields:
                    with st.expander(f"Document Evidence & Provenance ({len(doc_res.extracted_fields)} fields)"):
                        for ef in doc_res.extracted_fields:
                            tag = "EXPLICIT" if ef.extraction_type == "explicit" else "AI INFERRED"
                            st.markdown(
                                f"- `{tag}` **{ef.field_name}**: {ef.value} "
                                f"*(Source: {ef.source_filename} · {ef.source_location}, conf={ef.confidence:.2f})*"
                            )
                if doc_res.uncertainties:
                    st.info("**Uncertainties:** " + " | ".join(doc_res.uncertainties))

            if draft:
                st.markdown("**Competition Objectives:** " + "; ".join(draft.interpretation.intended_objectives))
                st.markdown(
                    "**Dynamically Identified Technical Domains & Subdomains** *(auto-derived from theme; no manual selection required)*:"
                )
                for dom in draft.domains:
                    st.markdown(
                        f"- **{dom.name}** (Priority {dom.search_priority}, Budget {dom.allocated_budget}) — "
                        f"Subdomains: *{', '.join(dom.subdomains[:3])}*"
                    )

            # Explicit Confirmation Actions
            act1, act2, act3 = st.columns(3)
            confirm_go = act1.button("Confirm and Continue", type="primary", use_container_width=True)
            edit_info = act2.button("Edit Information", use_container_width=True)
            reupload = act3.button("Re-upload Materials", use_container_width=True)

            if reupload:
                st.session_state["studio_attachments"] = {}
                st.session_state.pop("doc_extraction", None)
                st.session_state.pop("draft_theme_plan", None)
                st.session_state["uploader_nonce"] = st.session_state.get("uploader_nonce", 0) + 1
                st.rerun()

            if edit_info and draft:
                if verified_theme.strip() and verified_theme.strip() != draft.interpretation.theme:
                    draft = service.generate_theme_plan(
                        theme=verified_theme.strip(),
                        description=manual_desc,
                        official_guidelines=manual_guidelines,
                        competition_profile=profile_id,
                        selected_sources=selected_sources,
                        search_budget=int(search_budget),
                    )
                    draft.is_user_modified = True
                    st.session_state["draft_theme_plan"] = draft.model_dump()
                st.info("Updated theme interpretation. Review above and click Confirm and Continue when ready.")

            if confirm_go:
                if not verified_theme.strip():
                    st.error("Cannot start discovery without a confirmed Hackathon Theme.")
                else:
                    if doc_res:
                        doc_res.confirmed_by_user = True
                    final_plan = draft
                    if final_plan is None or verified_theme.strip() != final_plan.interpretation.theme:
                        final_plan = service.generate_theme_plan(
                            theme=verified_theme.strip(),
                            description=manual_desc,
                            official_guidelines=manual_guidelines,
                            competition_profile=profile_id,
                            selected_sources=selected_sources,
                            search_budget=int(search_budget),
                        )
                        if draft is not None:
                            final_plan.is_user_modified = True
                            final_plan.original_ai_snapshot = draft.original_ai_snapshot

                    budget = ExecutionBudget(
                        max_agent_instances=int(max_agents),
                        max_concurrent_tasks=int(max_conc),
                        max_replan_cycles=int(max_replans),
                        search_budget=int(search_budget),
                    )
                    with st.spinner("Running dynamic theme intelligence, parallel discovery, and agent investigation..."):
                        run = service.start_research_run(
                            query=verified_theme.strip(),
                            hackathon_theme=verified_theme.strip(),
                            hackathon_description=manual_desc,
                            official_guidelines=manual_guidelines,
                            requested_batch_size=int(batch_size),
                            competition_profile=profile_id,
                            selected_sources=selected_sources,
                            team_id=team_id,
                            generate_hypotheses=generate_hypotheses,
                            budget=budget,
                            approved_theme_plan=final_plan,
                            document_extraction=doc_res,
                        )
                    st.session_state["active_run_id"] = run.run_id
                    st.success(f"Run `{run.run_id}` finished with status: **{run.research_status.value}**")
                    if run.error_message:
                        st.warning(f"Note: {run.error_message}")

    runs = service.repo.list_runs(limit=10)
    if runs:
        st.divider()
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

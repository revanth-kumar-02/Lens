"""Conversation-first landing & persistent AI Research Assistant interface."""

from __future__ import annotations

import streamlit as st

from hacklens.agents.document_intelligence import UploadedFilePayload
from hacklens.agents.theme_resolver import collect_theme_options
from hacklens.config import ExecutionBudget
from hacklens.models.domain import (
    ConversationMessage,
    ConversationSession,
    DocumentExtractionResult,
    ThemeDiscoveryPlan,
    ThemeResolution,
)
from hacklens.services.research_service import ResearchService
from hacklens.ui.components import recommendation_badge

_SUGGESTED_PROMPTS = [
    ("Digital privacy & on-device AI", "I'm participating in a hackathon about digital privacy & on-device AI."),
    ("Sustainable agriculture in India", "Find me Indian hackathon problem statements around sustainable agriculture."),
    ("SIH rural healthcare diagnostics", "Smart India Hackathon ideas for rural healthcare diagnostics."),
]

_STAGE_LABELS = {
    "initialize_run": "Initializing research run",
    "interpret_theme": "Interpreting theme & generating dynamic domains",
    "discover_sources": "Generating source-specific search queries",
    "collect_problem_statements": "Discovering problem statements (DuckDuckGo / conditional Tavily)",
    "normalize_records": "Normalizing records & scoring theme relevance",
    "deduplicate_records": "Deduplicating & verifying source provenance",
    "screen_candidates": "Screening candidates & checking domain coverage",
    "replan_discovery": "Replanning discovery for uncovered domains",
    "create_investigation_plan": "Instantiating task-specific investigation agents",
    "execute_investigation_task": "Dynamic worker completed investigation task",
    "aggregate_evidence": "Aggregating collected evidence",
    "evaluate_evidence": "Evaluating evidence coverage & confidence",
    "replan_investigation": "Spawning follow-up agents for evidence gaps",
    "score_problem": "Scoring problem quality (100-pt rubric)",
    "validate_solution": "Validating solution hypotheses",
    "assess_team_feasibility": "Assessing team feasibility",
    "rank_candidates": "Ranking candidates & generating rejection rationales",
    "generate_final_report": "Finalizing evidence-backed report",
}


def _append_msg(conv: ConversationSession, role: str, content: str, attachments: list[str] | None = None, metadata: dict | None = None) -> None:
    conv.messages.append(
        ConversationMessage(
            role=role,
            content=content,
            attachments=attachments or [],
            metadata=metadata or {},
        )
    )


def _execute_discovery_in_chat(
    service: ResearchService,
    conv: ConversationSession,
    theme: str,
) -> None:
    """Stream real LangGraph updates inside st.status and post structured results."""
    plan = ThemeDiscoveryPlan.model_validate(conv.draft_theme_plan) if conv.draft_theme_plan else None
    doc = DocumentExtractionResult.model_validate(conv.doc_extraction) if conv.doc_extraction else None

    teams = service.repo.list_team_profiles()
    team_id = teams[0].team_id if teams else service.ensure_default_team().team_id
    budget = ExecutionBudget(max_agent_instances=24, max_concurrent_tasks=4, max_replan_cycles=1, search_budget=80)

    with st.status("Running autonomous theme discovery & dynamic agent investigation...", expanded=True) as status_box:
        def on_update(node_name: str, out: dict) -> None:
            label = _STAGE_LABELS.get(node_name, node_name)
            detail = ""
            if node_name == "collect_problem_statements":
                detail = f" — {len(out.get('raw_records', []))} raw candidates"
            elif node_name == "deduplicate_records":
                detail = f" — {len(out.get('problems', []))} unique statements"
            elif node_name == "create_investigation_plan":
                detail = f" — {len(out.get('pending_tasks', []))} dynamic agents spawned"
            elif node_name == "execute_investigation_task":
                ev_n = len(out.get("collected_evidence", []))
                detail = f" — +{ev_n} evidence item(s)"
            st.write(f"• **{label}**{detail}")
            conv.current_graph_checkpoint = node_name

        run = service.stream_research_run(
            query=theme,
            hackathon_theme=theme,
            requested_batch_size=12,
            team_id=team_id,
            generate_hypotheses=True,
            budget=budget,
            approved_theme_plan=plan,
            document_extraction=doc,
            on_stage_update=on_update,
        )
        status_box.update(
            label=f"Research {run.research_status.value}: {run.run_id}",
            state="complete" if run.research_status.value == "completed" else "error",
        )

    conv.run_id = run.run_id
    conv.theme_approval_status = "approved"
    conv.research_status = run.research_status.value
    st.session_state["active_run_id"] = run.run_id

    problems = service.repo.list_problems(run.run_id)
    passed = [p for p in problems if p.screening_passed]
    evals = sorted(
        service.repo.list_evaluations(run.run_id),
        key=lambda e: e.competitive_readiness_score,
        reverse=True,
    )
    top_ids = [e.problem_id for e in evals[:3]]
    summary_lines = [
        f"Completed research run `{run.run_id}` for **{theme}**.",
        f"- **Unique relevant problem statements:** {len(passed)} (of {len(problems)} discovered)",
        f"- **Evaluated opportunities:** {len(evals)}",
    ]
    if len(passed) < 12:
        summary_lines.append(
            "- **Research note:** Fewer than 12 verified statements matched the theme; results were not fabricated."
        )
    _append_msg(
        conv,
        "assistant",
        "\n".join(summary_lines),
        metadata={"run_id": run.run_id, "top_problem_ids": top_ids},
    )
    service.repo.save_conversation(conv)


def _handle_user_turn(
    service: ResearchService,
    conv: ConversationSession,
    user_text: str,
    attachments: dict[str, UploadedFilePayload],
) -> None:
    attached_names = list(attachments.keys())
    _append_msg(conv, "user", user_text or "[Uploaded competition materials]", attachments=attached_names)
    if conv.title == "New Hackathon Research" and user_text.strip():
        conv.title = user_text.strip()[:52]

    low = user_text.strip().lower()

    # 1. Blueprint intent for selected problem
    if conv.selected_problem_id and any(k in low for k in ("blueprint", "technical solution", "architecture", "investigate this problem")):
        with st.status("Generating team-adapted Solution Blueprint...", expanded=True):
            bp = service.generate_solution_blueprint(conv.selected_problem_id)
        if bp:
            _append_msg(
                conv,
                "assistant",
                f"Generated Solution Blueprint `{bp.blueprint_id}` for your selected problem. "
                f"Open **Solution Blueprint** in the sidebar to inspect all 8 sections, edit DB/API notes, or export the 14-section PDF.",
                metadata={"blueprint_problem_id": conv.selected_problem_id},
            )
            st.session_state["blueprint_problem_id"] = conv.selected_problem_id
            service.repo.save_conversation(conv)
            return

    # 2. Confirming a pending theme interpretation
    if conv.theme_approval_status == "pending_confirmation" and any(
        w in low for w in ("confirm", "yes", "start", "proceed", "go ahead", "looks good")
    ):
        _execute_discovery_in_chat(service, conv, conv.extracted_theme)
        return

    # 3. Follow-up Q&A on an already-completed run (without attachments)
    if conv.run_id and not attachments and conv.theme_approval_status == "approved":
        answer = service.answer_research_question(conv.run_id, user_text)
        _append_msg(conv, "assistant", answer)
        service.repo.save_conversation(conv)
        return

    # 4. Document Intelligence (do NOT pass raw conversational sentence as manual_theme)
    doc_res: DocumentExtractionResult | None = None
    if attachments:
        with st.status("Analyzing uploaded competition materials (OCR / Vision / PDF)...", expanded=True) as s:
            doc_res = service.analyze_uploaded_materials(
                files=list(attachments.values()),
                manual_theme="",
            )
            conv.doc_extraction = doc_res.model_dump()
            conv.uploaded_filenames.extend(attached_names)
            new_opts = collect_theme_options(doc_res)
            if new_opts:
                conv.extracted_theme_options = new_opts
            s.update(label="Document extraction complete", state="complete")

        if doc_res.needs_clarification and not conv.extracted_theme_options:
            conv.theme_approval_status = "needs_clarification"
            _append_msg(
                conv,
                "assistant",
                f"{doc_res.clarification_prompt}\n\n"
                + (f"**Uncertainties:** {'; '.join(doc_res.uncertainties)}" if doc_res.uncertainties else ""),
            )
            service.repo.save_conversation(conv)
            return
    elif conv.doc_extraction:
        doc_res = DocumentExtractionResult.model_validate(conv.doc_extraction)

    # 5. Structured Intent Classification & Theme Resolution
    resolution: ThemeResolution = service.resolve_theme_from_message(
        user_message=user_text,
        doc_extraction=doc_res if attachments else None,
        prior_options=conv.extracted_theme_options,
        prior_selected_theme=conv.extracted_theme or None,
        uploaded_filenames=conv.uploaded_filenames,
    )
    conv.theme_resolution = resolution.model_dump()
    if resolution.extracted_theme_options:
        conv.extracted_theme_options = resolution.extracted_theme_options

    if resolution.requires_clarification or not resolution.selected_theme:
        conv.theme_approval_status = "needs_clarification"
        _append_msg(
            conv,
            "assistant",
            resolution.clarification_reason or "Please specify the hackathon theme or upload a clearer poster.",
        )
        service.repo.save_conversation(conv)
        return

    resolved_theme = resolution.selected_theme
    with st.status("Interpreting resolved theme & validating technical domains...", expanded=False):
        plan = service.generate_theme_plan(
            theme=resolved_theme,
            description="\n".join(doc_res.problem_descriptions[:2]) if doc_res else "",
            official_guidelines="\n".join(doc_res.important_constraints[:3]) if doc_res else "",
        )
    conv.extracted_theme = resolved_theme
    conv.draft_theme_plan = plan.model_dump()
    conv.theme_approval_status = "pending_confirmation"

    dom_list = "\n".join(f"- **{d.name}** ({', '.join(d.subdomains[:2])})" for d in plan.domains)
    extracted_themes_block = ""
    if doc_res and doc_res.theme_options:
        lines = [
            f"**Theme {opt.option_number:02d}:** {opt.exact_theme_title}"
            for opt in doc_res.theme_options
        ]
        extracted_themes_block = "I've identified the following themes in your uploaded material:\n\n" + "\n\n".join(lines) + "\n\n"
    elif conv.extracted_theme_options and resolution.selection_source == "Uploaded poster":
        lines = [
            f"**Theme {idx:02d}:** {t}"
            for idx, t in enumerate(conv.extracted_theme_options, start=1)
        ]
        extracted_themes_block = "I've identified the following themes in your uploaded material:\n\n" + "\n\n".join(lines) + "\n\n"

    discrepancy_note = ""
    if doc_res and doc_res.discrepancies:
        discrepancy_note = "\n\n**Note:** " + "; ".join(
            f"{d.field}: your text (`{d.manual_value}`) vs. uploaded material (`{d.document_value}`)"
            for d in doc_res.discrepancies
        )

    _append_msg(
        conv,
        "assistant",
        f"{extracted_themes_block}"
        f"**Selected Theme:** {resolved_theme}  \n"
        f"**Selection source:** {resolution.selection_source} · **Selection method:** {resolution.selection_method}\n\n"
        f"**Dynamically Identified Technical Domains:**\n{dom_list}\n\n"
        f"**Search Strategy:** {plan.search_strategy}{discrepancy_note}\n\n"
        "Click **Confirm & Start Discovery** below, or reply with any corrections.",
        metadata={"awaiting_theme_confirmation": True},
    )
    service.repo.save_conversation(conv)


def render(service: ResearchService, conv: ConversationSession) -> None:
    is_empty = len(conv.messages) == 0

    if is_empty:
        st.markdown(
            """
            <div style="max-width:720px;margin:2.5rem auto 1.5rem auto;text-align:left;">
                <div class="hl-eyebrow">HACKLENS AI · DISCOVER. INVESTIGATE. VALIDATE. COMPETE.</div>
                <h1 class="hl-display-title" style="font-size:2.75rem;margin-bottom:0.65rem;">
                    What hackathon are you preparing for?
                </h1>
                <p class="hl-subtitle" style="font-size:1.05rem;">
                    Tell me about your hackathon, share its theme, or upload the competition poster.
                    I'll investigate the opportunities and help you find a problem worth solving.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        # Suggested starting prompts
        scols = st.columns(len(_SUGGESTED_PROMPTS))
        for idx, (short_label, full_prompt) in enumerate(_SUGGESTED_PROMPTS):
            if scols[idx].button(short_label, key=f"sug_{idx}", use_container_width=True):
                _handle_user_turn(service, conv, full_prompt, {})
                st.rerun()

    # Render conversation history
    for m_idx, msg in enumerate(conv.messages):
        with st.chat_message(msg.role):
            if msg.attachments:
                st.caption("Attachments: " + ", ".join(f"`{a}`" for a in msg.attachments))
            st.markdown(msg.content)

            # Theme confirmation action
            if (
                msg.metadata.get("awaiting_theme_confirmation")
                and conv.theme_approval_status == "pending_confirmation"
            ):
                if st.button("Confirm & Start Discovery", type="primary", key=f"confirm_theme_{m_idx}"):
                    _execute_discovery_in_chat(service, conv, conv.extracted_theme)
                    st.rerun()

            # Compact structured result cards in conversation
            if msg.metadata.get("run_id"):
                run_id = msg.metadata["run_id"]
                problems = {p.problem_id: p for p in service.repo.list_problems(run_id)}
                evals = {e.problem_id: e for e in service.repo.list_evaluations(run_id)}
                for pid in msg.metadata.get("top_problem_ids", []):
                    p = problems.get(pid)
                    ev = evals.get(pid)
                    if not p:
                        continue
                    with st.container(border=True):
                        c_info, c_act = st.columns([3, 1.4])
                        score_str = f"Problem {ev.problem_score:.1f}/100 · Team {ev.team_score:.1f}/100" if ev else ""
                        badge_html = recommendation_badge(ev.recommendation) if ev else ""
                        c_info.markdown(f"**{p.title}** &nbsp; {badge_html}", unsafe_allow_html=True)
                        c_info.caption(f"{p.competition} · {score_str} · {p.source_url}")
                        if c_act.button("Generate Blueprint", key=f"chat_bp_{pid}_{m_idx}", use_container_width=True):
                            conv.selected_problem_id = pid
                            service.repo.save_conversation(conv)
                            st.session_state["blueprint_problem_id"] = pid
                            st.session_state["nav_page"] = "Solution Blueprint"
                            st.rerun()

                b1, b2 = st.columns(2)
                if b1.button("Explore All Results", key=f"nav_exp_{m_idx}", use_container_width=True):
                    st.session_state["active_run_id"] = run_id
                    st.session_state["nav_page"] = "Problem Explorer"
                    st.rerun()
                if b2.button("Compare Opportunities", key=f"nav_cmp_{m_idx}", use_container_width=True):
                    st.session_state["active_run_id"] = run_id
                    st.session_state["nav_page"] = "Competitive Analysis"
                    st.rerun()

            if msg.metadata.get("blueprint_problem_id"):
                if st.button("Open Solution Blueprint Workspace", type="primary", key=f"open_bp_{m_idx}"):
                    st.session_state["blueprint_problem_id"] = msg.metadata["blueprint_problem_id"]
                    st.session_state["nav_page"] = "Solution Blueprint"
                    st.rerun()

    # Native chat input with integrated paperclip attachment button (PNG, JPG, WEBP, PDF)
    submission = st.chat_input(
        "Describe your hackathon, share a theme, or attach a poster / PDF...",
        accept_file="multiple",
        file_type=["png", "jpg", "jpeg", "webp", "pdf"],
    )
    if submission is not None:
        user_text = getattr(submission, "text", str(submission)) or ""
        uploaded_list = getattr(submission, "files", []) or []
        atts_copy: dict[str, UploadedFilePayload] = {}
        for uf in uploaded_list:
            atts_copy[uf.name] = UploadedFilePayload(
                filename=uf.name,
                mime_type=uf.type or "application/octet-stream",
                data=uf.getvalue(),
            )
        _handle_user_turn(service, conv, user_text, atts_copy)
        st.rerun()

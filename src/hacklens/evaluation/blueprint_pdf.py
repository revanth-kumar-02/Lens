"""Professional 14-section PDF exporter for SolutionBlueprint using fpdf2."""

from __future__ import annotations

from fpdf import FPDF
from fpdf.fonts import FontFace

from hacklens.models.domain import ProblemStatement, SolutionBlueprint, TeamProfile


def _safe_text(text: str | None) -> str:
    """Normalize Unicode punctuation to Latin-1 safe characters for built-in PDF fonts."""
    if not text:
        return ""
    replacements = {
        "\u2014": "--",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u2192": "->",
        "\u00b7": "|",
    }
    out = str(text)
    for k, v in replacements.items():
        out = out.replace(k, v)
    return out.encode("latin-1", errors="replace").decode("latin-1")


class _BlueprintPDF(FPDF):
    def __init__(self, doc_title: str) -> None:
        super().__init__()
        self.doc_title = _safe_text(doc_title)[:75]
        self.alias_nb_pages()
        self.set_auto_page_break(auto=True, margin=18)

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(161, 58, 21)
        self.cell(0, 6, f"HACKLENS AI  |  {self.doc_title}", align="L", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(226, 217, 206)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)

    def footer(self) -> None:
        if self.page_no() == 1:
            return
        self.set_y(-14)
        self.set_font("Helvetica", "", 8)
        self.set_text_color(99, 94, 86)
        self.cell(0, 8, f"Page {self.page_no()} of {{nb}}", align="R")

    def section_heading(self, num: int, title: str) -> None:
        self.ln(4)
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(161, 58, 21)
        self.cell(0, 8, _safe_text(f"{num}. {title}"), new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(226, 217, 206)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)
        self.set_text_color(31, 27, 21)

    def body_para(self, text: str) -> None:
        self.set_x(self.l_margin)
        self.set_font("Helvetica", "", 10)
        self.set_text_color(31, 27, 21)
        self.multi_cell(self.epw, 5.5, _safe_text(text))
        self.ln(2)

    def bullet_list(self, label: str, items: list[str]) -> None:
        self.set_x(self.l_margin)
        if label:
            self.set_font("Helvetica", "B", 10)
            self.cell(self.epw, 6, _safe_text(label), new_x="LMARGIN", new_y="NEXT")
        self.set_font("Helvetica", "", 9.5)
        for item in items:
            self.set_x(self.l_margin)
            self.multi_cell(self.epw, 5, _safe_text(f"  - {item}"))
        self.ln(2)


def export_blueprint_pdf(
    blueprint: SolutionBlueprint,
    problem: ProblemStatement,
    team: TeamProfile,
) -> bytes:
    """Render a 14-section Solution Blueprint PDF and return raw bytes."""
    pdf = _BlueprintPDF(problem.title)

    # 1. Cover Page
    pdf.add_page()
    pdf.set_fill_color(255, 248, 242)
    pdf.rect(0, 0, 210, 297, style="F")
    pdf.set_y(45)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(161, 58, 21)
    pdf.cell(0, 8, "HACKLENS AI  |  SOLUTION BLUEPRINT", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "B", 22)
    pdf.set_text_color(31, 27, 21)
    pdf.multi_cell(pdf.epw, 10, _safe_text(problem.title))
    pdf.ln(8)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(87, 66, 59)
    pdf.cell(pdf.epw, 7, _safe_text(f"Competition: {problem.competition}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(pdf.epw, 7, _safe_text(f"Organizer: {problem.organizer}"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(pdf.epw, 7, _safe_text(f"Prepared For Team: {team.name} ({team.members} members, {team.available_dev_time_hours}h)"), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(pdf.epw, 7, _safe_text(f"Blueprint ID: {blueprint.blueprint_id}  |  Generated: {blueprint.updated_at[:10]}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(10)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "I", 9.5)
    pdf.multi_cell(pdf.epw, 5.5, _safe_text(blueprint.team_adaptation_notes))

    # 2. Table of Contents Page
    pdf.add_page()
    pdf.section_heading(1, "Table of Contents")
    toc_entries = [
        "2. Problem Statement",
        "3. Problem Analysis",
        "4. Research Findings",
        "5. Existing Solution Comparison",
        "6. Proposed Solution",
        "7. System Architecture & Diagram",
        "8. Technology Stack & Justifications",
        "9. Database & API Design",
        "10. Phased Implementation Roadmap",
        "11. Hackathon MVP Scope & Strategy",
        "12. Testing & Demonstration Strategy",
        "13. Risks, Constraints & Limitations",
        "14. References & Source URLs",
    ]
    pdf.bullet_list("", toc_entries)

    # Content Pages
    pdf.add_page()

    # 2. Problem Statement
    pdf.section_heading(2, "Problem Statement")
    pdf.body_para(f"Title: {problem.title}")
    pdf.body_para(problem.description)
    pdf.body_para(f"Official Source: {problem.source_url} ({problem.verification_status.value})")

    # 3. Problem Analysis
    pu = blueprint.problem_understanding
    pdf.section_heading(3, "Problem Analysis")
    pdf.body_para(pu.problem_context)
    pdf.bullet_list("Stakeholders:", pu.stakeholders)
    pdf.bullet_list("Root Causes:", pu.root_causes)
    pdf.bullet_list("Actual Requirements:", pu.actual_requirements)
    pdf.bullet_list("Constraints & Assumptions:", pu.constraints_and_assumptions)

    # 4. Research Findings
    sr = blueprint.solution_research
    pdf.section_heading(4, "Research Findings")
    pdf.bullet_list("Relevant Research Papers:", sr.research_papers)
    pdf.bullet_list("Open-Source Projects:", sr.open_source_projects)
    pdf.bullet_list("Limitations & Opportunities:", sr.limitations_and_opportunities)

    # 5. Existing Solution Comparison
    pdf.section_heading(5, "Existing Solution Comparison")
    pdf.bullet_list("Existing Commercial Products & Approaches:", sr.existing_products)
    pdf.bullet_list("Previous Implementations:", sr.previous_implementations)

    # 6. Proposed Solution
    ps = blueprint.proposed_solution
    pdf.section_heading(6, "Proposed Solution")
    pdf.body_para(f"Recommended Solution: {ps.recommended_solution}")
    pdf.body_para(f"How It Works: {ps.how_it_works}")
    pdf.bullet_list("Core Features:", ps.core_features)
    pdf.bullet_list("Key Components:", ps.key_components)
    pdf.body_para(f"Suitability: {ps.suitability_rationale}")
    pdf.body_para(f"Differentiation: {ps.differentiation}")

    # 7. Architecture Diagram
    arch = blueprint.system_architecture
    pdf.section_heading(7, "System Architecture & Diagram")
    pdf.body_para(f"Data Flow: {arch.data_flow}")
    pdf.body_para(f"Backend / Frontend Interactions: {arch.backend_frontend_interactions}")
    pdf.bullet_list("Component Responsibilities:", arch.component_responsibilities)
    pdf.bullet_list("AI/ML Components:", arch.ai_ml_components)
    pdf.set_x(pdf.l_margin)
    pdf.set_font("Courier", "", 8)
    pdf.set_fill_color(245, 237, 227)
    pdf.multi_cell(pdf.epw, 4.5, _safe_text(arch.mermaid_diagram), fill=True)
    pdf.ln(3)

    # 8. Technology Stack with Justifications (Structured Table)
    pdf.section_heading(8, "Technology Stack & Justifications")
    if blueprint.technology_stack:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", size=8.5)
        with pdf.table(
            col_widths=(28, 30, 52, 45, 35),
            headings_style=FontFace(emphasis="BOLD", color=(31, 27, 21), fill_color=(245, 237, 227)),
            text_align="LEFT",
            line_height=4.5,
        ) as table:
            hdr = table.row()
            for h in ("Category", "Technology", "Justification", "Responsibility", "Constraints"):
                hdr.cell(h)
            for tech in blueprint.technology_stack:
                row = table.row()
                row.cell(_safe_text(tech.category))
                row.cell(_safe_text(tech.technology))
                row.cell(_safe_text(tech.justification))
                row.cell(_safe_text(tech.responsibility))
                row.cell(_safe_text(tech.constraints))
        pdf.ln(3)

    # 9. Database and API Design
    pdf.section_heading(9, "Database & API Design")
    pdf.body_para(blueprint.database_and_api_design)

    # 10. Implementation Roadmap
    pdf.section_heading(10, "Phased Implementation Roadmap")
    for phase in blueprint.implementation_roadmap:
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "B", 10)
        pdf.cell(
            pdf.epw,
            6,
            _safe_text(f"Phase {phase.phase_number}: {phase.phase_name} ({phase.estimated_effort})"),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.set_x(pdf.l_margin)
        pdf.set_font("Helvetica", "", 9.5)
        pdf.multi_cell(
            pdf.epw,
            5,
            _safe_text(
                f"Tasks: {'; '.join(phase.tasks)}\n"
                f"Deliverables: {'; '.join(phase.deliverables)}\n"
                f"Dependencies: {', '.join(phase.dependencies) or 'None'}\n"
                f"Completion Criteria: {phase.completion_criteria}"
            ),
        )
        pdf.ln(1.5)

    # 11. Hackathon MVP Scope
    mvp = blueprint.mvp_strategy
    pdf.section_heading(11, "Hackathon MVP Scope & Strategy")
    pdf.body_para(f"Minimum Viable Prototype: {mvp.minimum_viable_prototype}")
    pdf.bullet_list("Essential Features:", mvp.essential_features)
    pdf.bullet_list("Optional Features:", mvp.optional_features)
    pdf.bullet_list("Future Improvements:", mvp.future_improvements)
    pdf.bullet_list("Do Not Attempt Within Hackathon Time:", mvp.do_not_attempt)

    # 12. Testing Strategy
    rv = blueprint.risks_and_validation
    pdf.section_heading(12, "Testing & Demonstration Strategy")
    pdf.body_para(f"Testing Strategy: {rv.testing_strategy}")
    pdf.body_para(f"Demonstration Plan: {rv.demonstration_plan}")

    # 13. Risks and Limitations
    pdf.section_heading(13, "Risks, Constraints & Limitations")
    pdf.bullet_list("Technical Risks:", rv.technical_risks)
    pdf.bullet_list("Data Availability Issues:", rv.data_availability_issues)
    pdf.bullet_list("API Dependencies:", rv.api_dependencies)
    pdf.bullet_list("Security & Privacy Concerns:", rv.security_privacy_concerns)
    pdf.bullet_list("Scalability Limitations:", rv.scalability_limitations)
    pdf.bullet_list("Assumptions Requiring Validation:", rv.assumptions_to_validate)

    # 14. References and Source URLs
    pdf.section_heading(14, "References & Source URLs")
    pdf.bullet_list("Evidence & Problem Sources:", sr.source_links or [problem.source_url])

    return bytes(pdf.output())

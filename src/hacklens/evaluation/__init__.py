"""Evaluation and evidence intelligence package."""

from hacklens.evaluation.blueprint_pdf import export_blueprint_pdf
from hacklens.evaluation.evidence_engine import EvidenceAssessment, assess_evidence, detect_contradictions
from hacklens.evaluation.problem_scorer import score_problem_statement
from hacklens.evaluation.ranker import build_final_evaluation, export_ranked_json, export_ranked_markdown
from hacklens.evaluation.solution_validator import (
    HYPOTHESIS_DISCLAIMER,
    generate_solution_hypothesis,
    validate_solution_proposal,
)
from hacklens.evaluation.team_assessor import assess_team_feasibility

__all__ = [
    "EvidenceAssessment",
    "HYPOTHESIS_DISCLAIMER",
    "assess_evidence",
    "assess_team_feasibility",
    "build_final_evaluation",
    "detect_contradictions",
    "export_blueprint_pdf",
    "export_ranked_json",
    "export_ranked_markdown",
    "generate_solution_hypothesis",
    "score_problem_statement",
    "validate_solution_proposal",
]

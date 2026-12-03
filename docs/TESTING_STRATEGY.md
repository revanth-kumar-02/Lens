# HackLens AI — Testing Strategy

Automated tests run with **Pytest** (`pytest` + `pytest-asyncio`) using mocked external APIs so zero Groq or Tavily credits are consumed during CI.

---

## 1. Test Suite Inventory (`tests/`)

| Test File | Scope & Verified Behaviors |
|---|---|
| `tests/test_models.py` | 100-pt rubric weight sums (Problem, Solution, Team), recommendation thresholds, low-coverage gating, critical-risk rejection. |
| `tests/test_persistence.py` | SQLite WAL CRUD roundtrips (`ResearchRun`, `ProblemStatement`, `Evidence`, `TeamProfile`, `Evaluation`, dashboard stats). |
| `tests/test_tools_security.py` | Indirect prompt-injection sanitization (`sanitize_untrusted_text`), official vs. secondary provenance, `ToolPermissionError` enforcement, conditional JS-shell detection (`ExtractionOutcome`). |
| `tests/test_dynamic_agents.py` | `InvestigationPlanner` domain-tailored tasks, `DynamicAgentFactory` budget cap (`AgentBudgetExceededError`), gap-driven replanning. |
| `tests/test_theme_intelligence.py` | Dynamic domain differentiation per theme, HITL auditability (`original_ai_snapshot`), off-theme rejection, parallel discovery & coverage-gap replanning. |
| `tests/test_document_intelligence.py` | PDF `Page N` provenance, explicit vs. inferred field tagging, discrepancy detection, unclear poster clarification gate, SQLite persistence. |
| `tests/test_search_providers.py` | DuckDuckGo default search, Tavily conditional invocation & suppression when DDG suffices, canonical URL deduplication, timeouts, rate limits, missing API key, both-provider failure, invalid responses. |
| `tests/test_evaluation.py` | Contradiction & staleness detection, problem scoring, clearly labeled AI hypotheses, team feasibility, Markdown report export. |
| `tests/test_solution_blueprint.py` | Team-aware `BlueprintGenerator`, dedicated `build_blueprint_graph()` LangGraph execution & approval interrupt, per-section regeneration, SQLite persistence, 14-section `fpdf2` PDF export (with TOC & table). |
| `tests/test_graph.py` | End-to-end 19-node LangGraph execution with mocked search and `SqliteSaver` checkpointing. |

---

## 2. Running Tests

```powershell
.venv\Scripts\pytest.exe -v
```

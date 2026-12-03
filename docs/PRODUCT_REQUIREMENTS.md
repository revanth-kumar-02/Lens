# HackLens AI — Product Requirements Document

**Product:** HackLens AI  
**Tagline:** Discover. Investigate. Validate. Compete.  
**Core Principle:** Optimize for **decision quality**, not agent count. HackLens AI must be willing to conclude: *"Do not choose this problem statement. The evidence does not justify pursuing it."*

---

## 1. Functional Requirements Summary

| ID | Capability | Key Requirements |
|---|---|---|
| **FR-00** | Autonomous Theme Intelligence | Accept hackathon theme (manual or uploaded posters/PDFs), semantically interpret objectives/concepts, dynamically generate non-hardcoded domains & subdomains, allocate budgets, score theme relevance, and replan on coverage gaps. |
| **FR-01** | Indian Hackathon Discovery | Discover up to 50 unique, normalized statements from SIH, MyGov, IIT/NIT, Unstop, Devfolio, and corporate/startup challenges; distinguish official vs. secondary sources. |
| **FR-02** | Batch Processing & Recovery | Configurable batch size (`1–50`), URL + content deduplication, partial result preservation, fault isolation, and checkpoint resume. |
| **FR-03** | Problem Validation | Investigate real-world significance, stakeholders, existing solutions, research landscape, innovation gaps, complexity, and feasibility. |
| **FR-04** | Existing Solution Investigation | Surface commercial products, GitHub repos, academic papers, prior hackathon projects, and accessible patents. |
| **FR-05** | Solution Validation | Validate user-submitted solutions or clearly labeled unverified AI hypotheses against fit, validity, novelty, data, and 36h prototype feasibility. |
| **FR-06** | Team Capability Assessment | Evaluate against configurable `TeamProfile` (members, languages, frameworks, AI/ML/backend/frontend/mobile/cloud experience, hardware, hours, budget, APIs, datasets). |
| **FR-07** | Final Evaluation & Ranking | Separate 100-pt Problem, Solution, and Team Feasibility scorecards; evidence coverage & confidence; explicit rejection reasons. |
| **FR-08** | Document Intelligence (Section 6) | Multi-file upload (`PNG`, `JPG`, `JPEG`, `WEBP`, `PDF`), OCR/Vision + PDF extraction, explicit vs. inferred tagging, discrepancy detection, and HITL confirmation gate. |
| **FR-09** | Solution Blueprint Generator (Section 11) | Deep research, team-adapted architecture + Mermaid diagram, justified tech stack, 8-phase roadmap, MVP scope boundaries, section regeneration, and 14-section PDF export. |

---

## 2. Non-Goals

- Guaranteeing hackathon wins or automatically submitting entries.
- Treating LLM opinions or unverified search snippets as verified facts.
- Recommending technologies without team/constraint justification.
- Claiming exhaustive coverage of all hackathons on the internet.

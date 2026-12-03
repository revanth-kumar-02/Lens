"""Tool registry with strict per-agent permission enforcement."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from hacklens.tools.extract import ContentExtractor
from hacklens.tools.search import SearchResult, SearchService


class ToolPermissionError(PermissionError):
    """Raised when an agent attempts to invoke an unpermitted tool."""


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    fn: Callable[..., Any]


class ToolRegistry:
    """Central registry of research tools. Agents only see tools in their permitted_tools list."""

    AVAILABLE_TOOL_NAMES = (
        "web_search",
        "academic_search",
        "github_search",
        "patent_search",
        "dataset_search",
        "extract_page",
    )

    def __init__(
        self,
        search_service: SearchService,
        extractor: ContentExtractor,
    ) -> None:
        self.search_service = search_service
        self.extractor = extractor
        self._tools: dict[str, ToolDefinition] = {
            "web_search": ToolDefinition(
                name="web_search",
                description="General web search for real-world significance, products, and industry deployments.",
                fn=lambda query, max_results=6: self.search_service.search(query, max_results=max_results),
            ),
            "academic_search": ToolDefinition(
                name="academic_search",
                description="Search academic papers, arXiv, IEEE, and research publications.",
                fn=lambda query, max_results=5: self.search_service.search(
                    f"{query} (site:arxiv.org OR site:ieee.org OR site:acm.org OR research paper)",
                    max_results=max_results,
                ),
            ),
            "github_search": ToolDefinition(
                name="github_search",
                description="Search open-source GitHub repositories and previous hackathon projects.",
                fn=lambda query, max_results=5: self.search_service.search(
                    f"{query} (site:github.com OR site:devpost.com OR site:devfolio.co)",
                    max_results=max_results,
                ),
            ),
            "patent_search": ToolDefinition(
                name="patent_search",
                description="Search accessible patent databases such as Google Patents.",
                fn=lambda query, max_results=4: self.search_service.search(
                    f"{query} site:patents.google.com",
                    max_results=max_results,
                ),
            ),
            "dataset_search": ToolDefinition(
                name="dataset_search",
                description="Search public datasets on Kaggle, HuggingFace, data.gov.in, and Zenodo.",
                fn=lambda query, max_results=5: self.search_service.search(
                    f"{query} (site:kaggle.com OR site:huggingface.co/datasets OR site:data.gov.in OR dataset)",
                    max_results=max_results,
                ),
            ),
            "extract_page": ToolDefinition(
                name="extract_page",
                description="Extract and sanitize text from a specific web URL.",
                fn=lambda url: self.extractor.extract_url(url),
            ),
        }

    def execute(
        self,
        tool_name: str,
        permitted_tools: list[str],
        **kwargs: Any,
    ) -> list[SearchResult] | str:
        """Execute a tool ONLY if it is explicitly in permitted_tools."""
        if tool_name not in permitted_tools:
            raise ToolPermissionError(
                f"Agent is not permitted to use tool '{tool_name}'. Permitted: {permitted_tools}"
            )
        if tool_name not in self._tools:
            raise ValueError(f"Unknown tool '{tool_name}'.")
        return self._tools[tool_name].fn(**kwargs)

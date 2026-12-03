"""Groq LLM client with budget tracking, retries, and structured output support."""

from __future__ import annotations

import json
import logging
import threading
from typing import TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from hacklens.config import ExecutionBudget, Settings, get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class BudgetExhaustedError(RuntimeError):
    """Raised when LLM call or token budget for a research run is exhausted."""


class BudgetedGroqClient:
    """Thread-safe Groq wrapper enforcing ExecutionBudget limits."""

    def __init__(
        self,
        settings: Settings | None = None,
        budget: ExecutionBudget | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.budget = budget or ExecutionBudget()
        self._lock = threading.Lock()
        self.llm_calls = 0
        self.tokens_used = 0

    @property
    def is_configured(self) -> bool:
        return self.settings.has_groq

    def _reserve_call(self, estimated_tokens: int = 1000) -> None:
        with self._lock:
            if self.llm_calls >= self.budget.max_llm_calls:
                raise BudgetExhaustedError(
                    f"Max LLM calls ({self.budget.max_llm_calls}) exhausted."
                )
            if self.tokens_used + estimated_tokens > self.budget.token_budget:
                raise BudgetExhaustedError(
                    f"Token budget ({self.budget.token_budget}) exhausted."
                )
            self.llm_calls += 1

    def _record_usage(self, response: object, fallback_chars: int = 0) -> None:
        tokens = 0
        meta = getattr(response, "response_metadata", None) or {}
        usage = meta.get("token_usage") or meta.get("usage") or {}
        if isinstance(usage, dict):
            tokens = int(usage.get("total_tokens", 0) or 0)
        if tokens <= 0 and fallback_chars > 0:
            tokens = max(50, fallback_chars // 4)
        with self._lock:
            self.tokens_used += tokens

    def _get_model(self, fast: bool = False, temperature: float = 0.1) -> ChatGroq:
        if not self.is_configured:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        model_name = (
            self.settings.hacklens_fast_model
            if fast
            else self.settings.hacklens_llm_model
        )
        return ChatGroq(
            api_key=self.settings.groq_api_key,
            model=model_name,
            temperature=temperature,
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def invoke_text(
        self,
        system_prompt: str,
        user_prompt: str,
        fast: bool = False,
        temperature: float = 0.1,
    ) -> str:
        """Invoke Groq chat model and return plain text."""
        self._reserve_call(estimated_tokens=max(500, (len(system_prompt) + len(user_prompt)) // 3))
        llm = self._get_model(fast=fast, temperature=temperature)
        resp = llm.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )
        content = str(getattr(resp, "content", resp))
        self._record_usage(resp, fallback_chars=len(system_prompt) + len(user_prompt) + len(content))
        return content

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def invoke_structured(
        self,
        schema: type[T],
        system_prompt: str,
        user_prompt: str,
        fast: bool = False,
        temperature: float = 0.0,
    ) -> T:
        """Invoke Groq chat model with Pydantic structured output validation via json_mode."""
        self._reserve_call(estimated_tokens=max(600, (len(system_prompt) + len(user_prompt)) // 3))
        llm = self._get_model(fast=fast, temperature=temperature)
        schema_json = json.dumps(schema.model_json_schema())
        json_system = (
            f"{system_prompt}\n\n"
            f"Respond ONLY with a valid JSON object matching this JSON Schema:\n{schema_json}"
        )
        structured_llm = llm.with_structured_output(schema, method="json_mode")
        result = structured_llm.invoke(
            [
                SystemMessage(content=json_system),
                HumanMessage(content=user_prompt),
            ]
        )
        self._record_usage(result, fallback_chars=len(system_prompt) + len(user_prompt) + 600)
        if isinstance(result, schema):
            return result
        return schema.model_validate(result)

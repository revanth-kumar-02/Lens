"""LLM client supporting OpenRouter (multi-model) and Groq with budgets, retries, and structured outputs."""

from __future__ import annotations

import json
import logging
import re
import threading
from typing import Any, TypeVar

import httpx
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from hacklens.config import ExecutionBudget, Settings, get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

OPENROUTER_CATALOG: list[dict[str, str]] = [
    {"id": "nvidia/nemotron-3-ultra-550b-a55b:free", "label": "Nemotron 3 Ultra (Free)"},
    {"id": "nvidia/nemotron-3.5-lightning:free", "label": "Nemotron 3.5 Lightning (Free)"},
    {"id": "prime-intellect/intellect-4:free", "label": "INTELLECT-4 (Free)"},
    {"id": "z-ai/glm-5.3:free", "label": "GLM 5.3 (Free)"},
    {"id": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free", "label": "Nemotron 3 Nano Omni (Free)"},
    {"id": "scaledown/toolcall-fast:free", "label": "ScaleDown Toolcall Fast (Free)"},
    {"id": "openrouter/free", "label": "OpenRouter Free Router"},
]

TOOL_ONLY_MODELS = {
    "scaledown/toolcall-fast:free",
    "scaledown/toolcall:free",
}


class BudgetExhaustedError(RuntimeError):
    """Raised when LLM call or token budget for a research run is exhausted."""


def _extract_json_object(raw: str) -> dict[str, Any]:
    """Parse JSON even if wrapped in markdown code fences."""
    cleaned = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    return json.loads(cleaned)


class BudgetedGroqClient:
    """Thread-safe LLM wrapper routing to OpenRouter first (if configured) with Groq fallback."""

    def __init__(
        self,
        settings: Settings | None = None,
        budget: ExecutionBudget | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.budget = budget or ExecutionBudget()
        self._lock = threading.Lock()
        self._openrouter_key_idx = 0
        self.llm_calls = 0
        self.tokens_used = 0

    @property
    def is_configured(self) -> bool:
        return self.settings.has_openrouter or self.settings.has_groq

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

    def _record_usage_tokens(self, tokens: int) -> None:
        if tokens > 0:
            with self._lock:
                self.tokens_used += tokens

    def _record_usage(self, response: object, fallback_chars: int = 0) -> None:
        tokens = 0
        meta = getattr(response, "response_metadata", None) or {}
        usage = meta.get("token_usage") or meta.get("usage") or {}
        if isinstance(usage, dict):
            tokens = int(usage.get("total_tokens", 0) or 0)
        if tokens <= 0 and fallback_chars > 0:
            tokens = max(50, fallback_chars // 4)
        self._record_usage_tokens(tokens)

    def _invoke_openrouter(
        self,
        system_prompt: str,
        user_prompt: str,
        fast: bool = False,
        temperature: float = 0.1,
        json_mode: bool = False,
        model_override: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = None,
    ) -> dict[str, Any]:
        model_name = model_override or (
            self.settings.openrouter_fast_model
            if fast
            else self.settings.openrouter_model
        )
        payload: dict[str, Any] = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if model_name not in TOOL_ONLY_MODELS:
            payload["temperature"] = temperature
            if json_mode and not tools:
                payload["response_format"] = {"type": "json_object"}

        if tools:
            payload["tools"] = tools
            if tool_choice is not None:
                payload["tool_choice"] = tool_choice

        url = f"{self.settings.openrouter_base_url.rstrip('/')}/chat/completions"
        keys = self.settings.openrouter_api_keys
        if not keys:
            raise RuntimeError("OPENROUTER_API_KEY is not configured.")

        with self._lock:
            start_idx = self._openrouter_key_idx % len(keys)
            self._openrouter_key_idx = (self._openrouter_key_idx + 1) % len(keys)

        last_exc: Exception | None = None
        data: dict[str, Any] | None = None
        with httpx.Client(timeout=max(30.0, self.settings.http_timeout_sec * 2)) as client:
            for offset in range(len(keys)):
                api_key = keys[(start_idx + offset) % len(keys)]
                headers = {
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "X-Title": "HackLens AI",
                }
                try:
                    resp = client.post(url, headers=headers, json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    break
                except Exception as exc:
                    last_exc = exc
                    logger.warning("OpenRouter key #%d failed (%s); trying next key if available.", ((start_idx + offset) % len(keys)) + 1, exc)

        if data is None:
            raise last_exc or RuntimeError("All OpenRouter keys failed.")

        usage = data.get("usage") or {}
        total_tokens = int(usage.get("total_tokens", 0) or 0)
        message = data["choices"][0]["message"]
        if total_tokens <= 0:
            total_tokens = max(50, (len(system_prompt) + len(user_prompt) + len(str(message))) // 4)
        self._record_usage_tokens(total_tokens)
        return message

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=8),
        reraise=True,
    )
    def invoke_tools(
        self,
        system_prompt: str,
        user_prompt: str,
        tools: list[dict[str, Any]],
        tool_choice: Any = "auto",
        model: str = "scaledown/toolcall-fast:free",
    ) -> list[dict[str, Any]]:
        """Invoke an OpenRouter tool-calling model and return parsed tool calls."""
        if not self.settings.has_openrouter:
            raise RuntimeError("OPENROUTER_API_KEY is required for invoke_tools.")
        self._reserve_call(estimated_tokens=max(500, (len(system_prompt) + len(user_prompt)) // 3))
        message = self._invoke_openrouter(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            model_override=model,
            tools=tools,
            tool_choice=tool_choice,
        )
        raw_calls = message.get("tool_calls") or []
        parsed: list[dict[str, Any]] = []
        for call in raw_calls:
            fn = call.get("function") or {}
            args = fn.get("arguments", "{}")
            if isinstance(args, str):
                try:
                    args = _extract_json_object(args)
                except Exception:
                    args = {"raw": args}
            parsed.append({"name": fn.get("name", ""), "arguments": args, "id": call.get("id", "")})
        return parsed

    def _get_groq_model(self, fast: bool = False, temperature: float = 0.1) -> ChatGroq:
        if not self.settings.has_groq:
            raise RuntimeError("Neither OPENROUTER_API_KEY nor GROQ_API_KEY is configured.")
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
        """Invoke OpenRouter (preferred) or Groq chat model and return plain text."""
        self._reserve_call(estimated_tokens=max(500, (len(system_prompt) + len(user_prompt)) // 3))

        if self.settings.has_openrouter:
            try:
                msg = self._invoke_openrouter(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    fast=fast,
                    temperature=temperature,
                    json_mode=False,
                )
                return str(msg.get("content") or "")
            except Exception as exc:
                if not self.settings.has_groq:
                    raise
                logger.warning("OpenRouter text call failed, falling back to Groq: %s", exc)

        llm = self._get_groq_model(fast=fast, temperature=temperature)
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
        """Invoke OpenRouter (preferred) or Groq with Pydantic structured output validation."""
        self._reserve_call(estimated_tokens=max(600, (len(system_prompt) + len(user_prompt)) // 3))
        schema_json = json.dumps(schema.model_json_schema())
        json_system = (
            f"{system_prompt}\n\n"
            f"Respond ONLY with a valid JSON object matching this JSON Schema:\n{schema_json}"
        )

        if self.settings.has_openrouter:
            try:
                active_model = (
                    self.settings.openrouter_fast_model
                    if fast
                    else self.settings.openrouter_model
                )
                if active_model in TOOL_ONLY_MODELS:
                    fn_tool = {
                        "type": "function",
                        "function": {
                            "name": schema.__name__,
                            "description": f"Return structured {schema.__name__} output.",
                            "parameters": schema.model_json_schema(),
                        },
                    }
                    msg = self._invoke_openrouter(
                        system_prompt=system_prompt,
                        user_prompt=user_prompt,
                        fast=fast,
                        tools=[fn_tool],
                        tool_choice={"type": "function", "function": {"name": schema.__name__}},
                    )
                    calls = msg.get("tool_calls") or []
                    raw_args = calls[0]["function"]["arguments"] if calls else msg.get("content", "{}")
                    return schema.model_validate(_extract_json_object(str(raw_args)))

                msg = self._invoke_openrouter(
                    system_prompt=json_system,
                    user_prompt=user_prompt,
                    fast=fast,
                    temperature=temperature,
                    json_mode=True,
                )
                return schema.model_validate(_extract_json_object(str(msg.get("content") or "{}")))
            except Exception as exc:
                if not self.settings.has_groq:
                    raise
                logger.warning("OpenRouter structured call failed, falling back to Groq: %s", exc)

        llm = self._get_groq_model(fast=fast, temperature=temperature)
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

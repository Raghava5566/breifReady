"""Shared pytest fixtures and configurable FakeLLM for unit/API testing."""

from __future__ import annotations

import threading
from typing import Any, Callable, TypeVar

from pydantic import BaseModel

from app.llm_provider import validate_with_retry_once

T = TypeVar("T", bound=BaseModel)


class FakeLLM:
    """Thread-safe fake structured LLM supporting parallel LangGraph node calls."""

    def __init__(
        self,
        responses: dict[str, Any | list[Any] | Callable[[str, str], Any]],
        model_name: str = "fake-gemini-test",
    ) -> None:
        self._responses = responses
        self.model_name = model_name
        self._lock = threading.Lock()
        self.call_counts: dict[str, int] = {}
        self.recorded_prompts: dict[str, list[tuple[str, str]]] = {}

    def invoke_structured(
        self,
        schema: type[T],
        system_prompt: str,
        user_prompt: str,
        *,
        step_name: str = "llm_step",
    ) -> T:
        def _run_attempt(attempt: int) -> Any:
            with self._lock:
                count = self.call_counts.get(step_name, 0)
                self.call_counts[step_name] = count + 1
                self.recorded_prompts.setdefault(step_name, []).append((system_prompt, user_prompt))
                entry = self._responses.get(step_name)

            if entry is None:
                raise ValueError(f"No fake response configured for step '{step_name}'")
            if callable(entry):
                return entry(system_prompt, user_prompt)
            if isinstance(entry, list):
                idx = min(count, len(entry) - 1)
                value = entry[idx]
                if isinstance(value, Exception):
                    raise value
                return value
            if isinstance(entry, Exception):
                raise entry
            return entry

        return validate_with_retry_once(_run_attempt, schema, step_name)

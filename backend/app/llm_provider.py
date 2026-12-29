"""Single-module LLM provider layer for BriefReady.

ALL Google Gemini / LangChain provider code lives in this file.
Other modules depend only on the `StructuredLLM` protocol and typed exceptions.
"""

from __future__ import annotations

import json
import re
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)


# ---------------------------------------------------------------------------
# Provider-agnostic exceptions (mapped to readable HTTP responses in the API)
# ---------------------------------------------------------------------------


class LLMError(RuntimeError):
    """Base error for LLM provider failures."""

    code: str = "llm_error"


class MissingAPIKeyError(LLMError):
    code = "missing_api_key"


class LLMTimeoutError(LLMError):
    code = "llm_timeout"


class LLMRateLimitError(LLMError):
    code = "llm_rate_limit"


class LLMOutputError(LLMError):
    code = "llm_invalid_output"


class LLMProviderError(LLMError):
    code = "llm_provider_error"


# ---------------------------------------------------------------------------
# Provider Protocol (implemented by GeminiStructuredLLM and FakeLLM)
# ---------------------------------------------------------------------------


class StructuredLLM(Protocol):
    model_name: str

    def invoke_structured(
        self,
        schema: type[T],
        system_prompt: str,
        user_prompt: str,
        *,
        step_name: str = "llm_step",
    ) -> T:
        """Return a validated Pydantic instance of `schema`.

        Implementations must treat `user_prompt` content as untrusted data and retry
        once on invalid structured output before raising `LLMOutputError`.
        """
        ...


# ---------------------------------------------------------------------------
# Error classification helpers (never leak API keys or raw request text)
# ---------------------------------------------------------------------------


def _classify_provider_exception(exc: Exception, model_name: str) -> LLMError:
    """Map SDK/network exceptions into readable domain errors without leaking secrets."""
    exc_type = type(exc).__name__.lower()
    message = str(exc).lower()

    if isinstance(exc, LLMError):
        return exc

    if isinstance(exc, TimeoutError) or "timeout" in exc_type or "deadline" in message or "timed out" in message:
        return LLMTimeoutError(
            f"The AI service ({model_name}) timed out while analysing the request. Please try again."
        )

    if (
        "429" in message
        or "rate limit" in message
        or "rate_limit" in message
        or "quota" in message
        or "resourceexhausted" in exc_type
        or "resource exhausted" in message
        or "too many requests" in message
    ):
        return LLMRateLimitError(
            f"The AI service ({model_name}) rate limit was reached. Please wait a moment and try again."
        )

    if "api key" in message or "api_key" in message or "unauthenticated" in message or "401" in message:
        return MissingAPIKeyError(
            "LLM_API_KEY was rejected or is missing. Check your .env configuration and try again."
        )

    if "404" in message or "not found" in message:
        return LLMProviderError(
            f"Configured model '{model_name}' was not found by Google Gemini. Check LLM_MODEL in .env."
        )

    return LLMProviderError(
        f"The AI service ({model_name}) failed to process the request ({type(exc).__name__})."
    )


def _extract_json_object(raw_text: str) -> Any:
    """Attempt to extract JSON from a string response (handles markdown code fences)."""
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence:
        cleaned = fence.group(1).strip()
    return json.loads(cleaned)


def validate_with_retry_once(
    call_fn: Any,
    schema: type[T],
    step_name: str,
) -> T:
    """Execute `call_fn(attempt_index)` and validate against `schema`, retrying ONCE on
    invalid/unparseable output. Never retries on auth, timeout, or rate-limit errors."""
    last_error: Exception | None = None

    for attempt in range(2):
        try:
            raw_result = call_fn(attempt)
            if raw_result is None:
                raise ValueError("LLM returned empty structured output.")
            if isinstance(raw_result, schema):
                return raw_result
            if isinstance(raw_result, BaseModel):
                return schema.model_validate(raw_result.model_dump())
            if isinstance(raw_result, dict):
                return schema.model_validate(raw_result)
            if isinstance(raw_result, str):
                parsed = _extract_json_object(raw_result)
                return schema.model_validate(parsed)
            raise ValueError(f"Unsupported LLM output type: {type(raw_result).__name__}")
        except (ValidationError, ValueError, TypeError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt == 0:
                continue
            break

    raise LLMOutputError(
        f"The AI returned invalid output for step '{step_name}' after retrying once. "
        f"Please try again."
    ) from last_error


# ---------------------------------------------------------------------------
# Google Gemini Provider (default)
# ---------------------------------------------------------------------------


class GeminiStructuredLLM:
    """Google Gemini structured-output wrapper using langchain-google-genai."""

    def __init__(self, settings: Settings) -> None:
        if not settings.api_key_configured:
            raise MissingAPIKeyError(
                "LLM_API_KEY is not configured. Copy .env.example to .env and add your Google Gemini API key."
            )
        self.model_name = settings.llm_model
        self._timeout = settings.llm_timeout_seconds
        self._api_key = settings.llm_api_key

        from langchain_google_genai import ChatGoogleGenerativeAI

        # Note: Newer Gemini Flash-Lite models (e.g. gemini-3.5-flash-lite) manage sampling
        # internally and may ignore or reject legacy temperature overrides, so we pass
        # temperature=None. retries=0 ensures our own timeout/rate-limit/retry-once logic
        # governs error behavior cleanly.
        self._client = ChatGoogleGenerativeAI(
            model=self.model_name,
            api_key=self._api_key,
            request_timeout=self._timeout,
            retries=0,
            temperature=None,
        )

    def invoke_structured(
        self,
        schema: type[T],
        system_prompt: str,
        user_prompt: str,
        *,
        step_name: str = "llm_step",
    ) -> T:
        from langchain_core.messages import HumanMessage, SystemMessage

        structured_client = self._client.with_structured_output(schema)

        def _run_attempt(attempt: int) -> Any:
            sys_text = system_prompt
            if attempt == 1:
                sys_text = (
                    f"{system_prompt}\n\n"
                    "IMPORTANT: Your previous response did not match the required JSON schema. "
                    "Return ONLY valid structured data matching every required field and constraint."
                )
            messages = [SystemMessage(content=sys_text), HumanMessage(content=user_prompt)]
            try:
                return structured_client.invoke(messages)
            except (ValidationError, ValueError, TypeError, json.JSONDecodeError):
                raise
            except Exception as exc:
                raise _classify_provider_exception(exc, self.model_name) from exc

        return validate_with_retry_once(_run_attempt, schema, step_name)


def get_llm(settings: Settings | None = None) -> StructuredLLM:
    """Factory returning the configured default LLM provider (Google Gemini)."""
    resolved = settings or get_settings()
    return GeminiStructuredLLM(resolved)

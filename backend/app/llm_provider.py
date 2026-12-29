"""Single-module LLM provider layer for BriefReady.

ALL Google Gemini / LangChain provider code lives in this file.
Other modules depend only on the `StructuredLLM` protocol and typed exceptions.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import Settings, get_settings

logger = logging.getLogger("briefready.llm")

T = TypeVar("T", bound=BaseModel)

# Retry configuration for temporary Gemini / network failures.
MAX_TRANSIENT_ATTEMPTS: int = 3
RETRY_BACKOFF_DELAYS: tuple[float, ...] = (1.0, 2.0, 4.0)
TRANSIENT_HTTP_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})
PERMANENT_HTTP_STATUS_CODES: frozenset[int] = frozenset({400, 401, 403, 404})

_STATUS_CODE_RE = re.compile(r"\b(400|401|403|404|429|500|502|503|504)\b")

_PERMANENT_EXC_MARKERS: tuple[str, ...] = (
    "authentication",
    "unauthenticated",
    "permissiondenied",
    "invalidrequest",
    "badrequest",
    "modelnotfound",
    "notfound",
)

_PERMANENT_MSG_MARKERS: tuple[str, ...] = (
    "api key",
    "api_key",
    "invalid key",
    "unauthenticated",
    "unauthorized",
    "permission denied",
    "forbidden",
    "invalid argument",
    "not found",
)

_TRANSIENT_EXC_MARKERS: tuple[str, ...] = (
    "ratelimit",
    "resourceexhausted",
    "timeout",
    "deadlineexceeded",
    "connectionerror",
    "networkerror",
    "connecterror",
    "readerror",
    "writeerror",
    "closeerror",
    "pooltimeout",
    "connecttimeout",
    "readtimeout",
    "writetimeout",
    "remoteprotocolerror",
    "protocolerror",
    "proxyerror",
    "transporterror",
    "serviceunavailable",
    "internalservererror",
    "badgateway",
    "gatewaytimeout",
    "retryable",
)

_TRANSIENT_MSG_MARKERS: tuple[str, ...] = (
    "service unavailable",
    "temporarily unavailable",
    "unavailable",
    "internal server error",
    "internal error",
    "bad gateway",
    "gateway timeout",
    "overloaded",
    "try again",
    "rate limit",
    "rate_limit",
    "too many requests",
    "resource exhausted",
    "resourceexhausted",
    "quota",
    "timed out",
    "timeout",
    "deadline exceeded",
    "connection reset",
    "connection aborted",
    "connection refused",
    "connection closed",
    "connection error",
    "broken pipe",
    "network is unreachable",
    "temporary failure",
    "server disconnected",
    "eof occurred",
)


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


def _extract_status_code(exc: Exception) -> int | None:
    """Extract an HTTP status code from Gemini, httpx, or wrapped exceptions."""
    for attr in ("code", "status_code"):
        value = getattr(exc, attr, None)
        if isinstance(value, int) and 100 <= value <= 599:
            return value

    response = getattr(exc, "response", None)
    if response is not None:
        resp_status = getattr(response, "status_code", None)
        if isinstance(resp_status, int) and 100 <= resp_status <= 599:
            return resp_status

    cause = exc.__cause__ or exc.__context__
    if isinstance(cause, Exception) and cause is not exc:
        nested = _extract_status_code(cause)
        if nested is not None:
            return nested

    match = _STATUS_CODE_RE.search(str(exc))
    if match:
        return int(match.group(1))

    return None


def _iter_exception_chain(exc: BaseException) -> list[BaseException]:
    """Walk exception plus __cause__/__context__ chain safely (cycle-guarded)."""
    chain: list[BaseException] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or current.__context__
    return chain


def is_transient_provider_error(exc: Exception) -> bool:
    """Return True only for retryable temporary errors (429/500/502/503/504, timeouts,
    and transient network failures). Authentication and permanent errors return False."""
    if isinstance(exc, (MissingAPIKeyError, LLMOutputError)):
        return False

    if isinstance(exc, (LLMRateLimitError, LLMTimeoutError)):
        return True

    # Never retry permanent errors anywhere in the exception chain.
    for item in _iter_exception_chain(exc):
        item_type = type(item).__name__.lower()
        item_msg = str(item).lower()
        if any(marker in item_type for marker in _PERMANENT_EXC_MARKERS):
            return False
        if any(marker in item_msg for marker in _PERMANENT_MSG_MARKERS):
            return False

    status_code = _extract_status_code(exc)
    if status_code is not None:
        if status_code in PERMANENT_HTTP_STATUS_CODES:
            return False
        if status_code in TRANSIENT_HTTP_STATUS_CODES:
            return True

    for item in _iter_exception_chain(exc):
        if isinstance(item, (TimeoutError, ConnectionError)):
            return True
        item_type = type(item).__name__.lower()
        if any(marker in item_type for marker in _TRANSIENT_EXC_MARKERS):
            return True
        # Check MRO base names so httpx.TransportError / TimeoutException subclasses match.
        base_names = " ".join(cls.__name__.lower() for cls in type(item).__mro__)
        if "transporterror" in base_names or "timeoutexception" in base_names:
            return True
        item_msg = str(item).lower()
        if any(marker in item_msg for marker in _TRANSIENT_MSG_MARKERS):
            return True

    return False


def _classify_provider_exception(
    exc: Exception,
    model_name: str,
    *,
    attempts: int = 1,
) -> LLMError:
    """Map SDK/network exceptions into readable domain errors without leaking secrets."""
    if isinstance(exc, LLMError):
        return exc

    status_code = _extract_status_code(exc)
    chain = _iter_exception_chain(exc)
    exc_types = " ".join(type(item).__name__.lower() for item in chain)
    messages = " ".join(str(item).lower() for item in chain)
    attempt_note = f" after {attempts} attempts" if attempts > 1 else ""

    if (
        status_code in (401, 403)
        or "authentication" in exc_types
        or "permissiondenied" in exc_types
        or "api key" in messages
        or "api_key" in messages
        or "invalid key" in messages
        or "unauthenticated" in messages
        or "unauthorized" in messages
        or "permission denied" in messages
        or "forbidden" in messages
    ):
        return MissingAPIKeyError(
            "LLM_API_KEY was rejected or is missing. Check your .env configuration and try again."
        )

    if status_code == 404 or "modelnotfound" in exc_types or "not found" in messages:
        return LLMProviderError(
            f"Configured model '{model_name}' was not found by Google Gemini. Check LLM_MODEL in .env."
        )

    if status_code == 400 or "invalidrequest" in exc_types or "badrequest" in exc_types:
        return LLMProviderError(
            f"The AI service ({model_name}) rejected the request as invalid (HTTP 400)."
        )

    if (
        status_code == 429
        or "ratelimit" in exc_types
        or "rate limit" in messages
        or "rate_limit" in messages
        or "quota" in messages
        or "resourceexhausted" in exc_types
        or "resource exhausted" in messages
        or "too many requests" in messages
    ):
        return LLMRateLimitError(
            f"The AI service ({model_name}) rate limit was reached{attempt_note}. "
            "Please wait a moment and try again."
        )

    if (
        status_code == 504
        or isinstance(exc, TimeoutError)
        or "timeout" in exc_types
        or "deadlineexceeded" in exc_types
        or "deadline" in messages
        or "timed out" in messages
    ):
        return LLMTimeoutError(
            f"The AI service ({model_name}) timed out while analysing the request{attempt_note}. "
            "Please try again."
        )

    if status_code in (500, 502, 503):
        return LLMProviderError(
            f"The AI service ({model_name}) is temporarily unavailable (HTTP {status_code}){attempt_note}. "
            "Please try again shortly."
        )

    if is_transient_provider_error(exc):
        return LLMProviderError(
            f"A temporary network error occurred while contacting the AI service ({model_name})"
            f"{attempt_note}. Please try again."
        )

    return LLMProviderError(
        f"The AI service ({model_name}) failed to process the request ({type(exc).__name__})."
    )


def call_with_transient_retry(
    call_fn: Callable[[], Any],
    *,
    model_name: str,
    step_name: str = "llm_step",
    max_attempts: int = MAX_TRANSIENT_ATTEMPTS,
    backoff_delays: tuple[float, ...] = RETRY_BACKOFF_DELAYS,
    sleep_fn: Callable[[float], None] | None = None,
) -> Any:
    """Call `call_fn()` with exponential backoff retries for temporary Gemini/network errors.

    - Retries up to `max_attempts` total attempts (default: 3).
    - Uses `backoff_delays` schedule (1s, 2s, 4s) between failed transient attempts.
    - Does NOT retry auth errors, invalid API keys, validation errors, or other permanent errors.
    - Never logs API keys or request contents.
    """
    sleeper = sleep_fn if sleep_fn is not None else time.sleep

    for attempt in range(max_attempts):
        try:
            return call_fn()
        except (ValidationError, ValueError, TypeError, json.JSONDecodeError):
            # Handled by structured-output schema retry, not transient backoff.
            raise
        except Exception as exc:
            if not is_transient_provider_error(exc):
                raise _classify_provider_exception(exc, model_name, attempts=attempt + 1) from exc

            attempt_num = attempt + 1
            if attempt_num >= max_attempts:
                status_code = _extract_status_code(exc)
                logger.warning(
                    "Gemini step '%s' failed after %d/%d attempts (%s, status=%s).",
                    step_name,
                    attempt_num,
                    max_attempts,
                    type(exc).__name__,
                    status_code,
                )
                raise _classify_provider_exception(exc, model_name, attempts=max_attempts) from exc

            delay = backoff_delays[min(attempt, len(backoff_delays) - 1)]
            status_code = _extract_status_code(exc)
            logger.warning(
                "Temporary Gemini error on step '%s' (attempt %d/%d, %s, status=%s); "
                "retrying in %.1fs.",
                step_name,
                attempt_num,
                max_attempts,
                type(exc).__name__,
                status_code,
                delay,
            )
            sleeper(delay)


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
            return call_with_transient_retry(
                lambda: structured_client.invoke(messages),
                model_name=self.model_name,
                step_name=step_name,
            )

        return validate_with_retry_once(_run_attempt, schema, step_name)


def get_llm(settings: Settings | None = None) -> StructuredLLM:
    """Factory returning the configured default LLM provider (Google Gemini)."""
    resolved = settings or get_settings()
    return GeminiStructuredLLM(resolved)

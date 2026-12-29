"""Unit tests for Gemini temporary failure retries, exponential backoff, and error classification."""

from __future__ import annotations

import logging
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from google.genai.errors import ClientError, ServerError
from langchain_google_genai.chat_models import (
    GoogleAPIError,
    GoogleAuthenticationError,
    GoogleModelNotFoundError,
    GooglePermissionDeniedError,
    GoogleRateLimitError,
)
from pydantic import BaseModel

from app.config import Settings
from app.llm_provider import (
    MAX_TRANSIENT_ATTEMPTS,
    RETRY_BACKOFF_DELAYS,
    GeminiStructuredLLM,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    MissingAPIKeyError,
    call_with_transient_retry,
    is_transient_provider_error,
)


class _SampleSchema(BaseModel):
    answer: str


def _make_api_error(cls: type, code: int, message: str) -> Exception:
    return cls(code, {"error": {"code": code, "message": message, "status": "ERR"}})


def test_backoff_constants_match_spec() -> None:
    assert MAX_TRANSIENT_ATTEMPTS == 3
    assert RETRY_BACKOFF_DELAYS == (1.0, 2.0, 4.0)


@pytest.mark.parametrize("status_code", [429, 500, 502, 503, 504])
def test_transient_http_status_retries_and_succeeds(status_code: int) -> None:
    sleeps: list[float] = []
    attempts = 0
    err_cls = ClientError if status_code == 429 else ServerError

    def flaky_call() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise _make_api_error(err_cls, status_code, "Temporary upstream issue")
        return "ok"

    result = call_with_transient_retry(
        flaky_call,
        model_name="gemini-3.5-flash-lite",
        step_name="unit_test",
        sleep_fn=sleeps.append,
    )

    assert result == "ok"
    assert attempts == 3
    assert sleeps == [1.0, 2.0]


def test_transient_google_api_error_503_succeeds_on_second_attempt() -> None:
    sleeps: list[float] = []
    attempts = 0

    def flaky_call() -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise _make_api_error(GoogleAPIError, 503, "Service unavailable")
        return "recovered"

    result = call_with_transient_retry(
        flaky_call,
        model_name="gemini-3.5-flash-lite",
        sleep_fn=sleeps.append,
    )

    assert result == "recovered"
    assert attempts == 2
    assert sleeps == [1.0]


@pytest.mark.parametrize(
    "network_exc",
    [
        httpx.ConnectError("connection refused"),
        httpx.ReadTimeout("read timed out"),
        ConnectionResetError("reset by peer"),
        TimeoutError("timed out"),
    ],
)
def test_transient_network_errors_retry_and_succeed(network_exc: Exception) -> None:
    sleeps: list[float] = []
    attempts = 0

    def flaky_call() -> str:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise network_exc
        return "network-recovered"

    result = call_with_transient_retry(
        flaky_call,
        model_name="gemini-3.5-flash-lite",
        sleep_fn=sleeps.append,
    )

    assert result == "network-recovered"
    assert attempts == 2
    assert sleeps == [1.0]


def test_retry_exhaustion_503_raises_clear_error_without_leaking_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    secret_key = "SUPER_SECRET_GEMINI_KEY_XYZ"
    sleeps: list[float] = []
    attempts = 0

    def always_503() -> str:
        nonlocal attempts
        attempts += 1
        raise _make_api_error(GoogleAPIError, 503, f"Unavailable for key {secret_key}")

    with caplog.at_level(logging.DEBUG):
        with pytest.raises(LLMProviderError) as exc_info:
            call_with_transient_retry(
                always_503,
                model_name="gemini-3.5-flash-lite",
                step_name="requirement_extraction",
                sleep_fn=sleeps.append,
            )

    msg = str(exc_info.value)
    assert attempts == 3
    assert sleeps == [1.0, 2.0]
    assert "503" in msg
    assert "3 attempts" in msg
    assert secret_key not in msg
    assert secret_key not in caplog.text


def test_retry_exhaustion_429_raises_rate_limit_error() -> None:
    sleeps: list[float] = []
    attempts = 0

    def always_429() -> str:
        nonlocal attempts
        attempts += 1
        raise GoogleRateLimitError("429 Too Many Requests")

    with pytest.raises(LLMRateLimitError) as exc_info:
        call_with_transient_retry(
            always_429,
            model_name="gemini-3.5-flash-lite",
            sleep_fn=sleeps.append,
        )

    assert attempts == 3
    assert sleeps == [1.0, 2.0]
    assert "rate limit" in str(exc_info.value).lower()
    assert "3 attempts" in str(exc_info.value)


def test_retry_exhaustion_504_raises_timeout_error() -> None:
    sleeps: list[float] = []
    attempts = 0

    def always_504() -> str:
        nonlocal attempts
        attempts += 1
        raise _make_api_error(ServerError, 504, "Gateway Timeout")

    with pytest.raises(LLMTimeoutError) as exc_info:
        call_with_transient_retry(
            always_504,
            model_name="gemini-3.5-flash-lite",
            sleep_fn=sleeps.append,
        )

    assert attempts == 3
    assert sleeps == [1.0, 2.0]
    assert "timed out" in str(exc_info.value).lower()
    assert "3 attempts" in str(exc_info.value)


def test_retry_exhaustion_network_error_raises_provider_error() -> None:
    sleeps: list[float] = []
    attempts = 0

    def always_disconnect() -> str:
        nonlocal attempts
        attempts += 1
        raise httpx.RemoteProtocolError("server disconnected")

    with pytest.raises(LLMProviderError) as exc_info:
        call_with_transient_retry(
            always_disconnect,
            model_name="gemini-3.5-flash-lite",
            sleep_fn=sleeps.append,
        )

    assert attempts == 3
    assert sleeps == [1.0, 2.0]
    assert "network" in str(exc_info.value).lower()
    assert "3 attempts" in str(exc_info.value)


def test_exponential_backoff_schedule_1_2_4() -> None:
    sleeps: list[float] = []
    with pytest.raises(LLMProviderError):
        call_with_transient_retry(
            lambda: (_ for _ in ()).throw(_make_api_error(ServerError, 503, "down")),
            model_name="gemini-3.5-flash-lite",
            max_attempts=4,
            backoff_delays=RETRY_BACKOFF_DELAYS,
            sleep_fn=sleeps.append,
        )
    assert sleeps == [1.0, 2.0, 4.0]


@pytest.mark.parametrize(
    ("exc", "expected_cls"),
    [
        (GoogleAuthenticationError("Unauthenticated"), MissingAPIKeyError),
        (GooglePermissionDeniedError("Permission denied"), MissingAPIKeyError),
        (_make_api_error(ClientError, 401, "Invalid API key"), MissingAPIKeyError),
        (_make_api_error(ClientError, 403, "Forbidden"), MissingAPIKeyError),
        (_make_api_error(ClientError, 400, "API_KEY_INVALID"), MissingAPIKeyError),
        (_make_api_error(ClientError, 400, "Malformed payload"), LLMProviderError),
        (GoogleModelNotFoundError("404 model not found"), LLMProviderError),
        (_make_api_error(ClientError, 404, "Model not found"), LLMProviderError),
        (RuntimeError("Unknown permanent bug"), LLMProviderError),
    ],
)
def test_permanent_errors_are_never_retried(
    exc: Exception,
    expected_cls: type[Exception],
) -> None:
    assert is_transient_provider_error(exc) is False
    sleeps: list[float] = []
    attempts = 0

    def fail_permanent() -> str:
        nonlocal attempts
        attempts += 1
        raise exc

    with pytest.raises(expected_cls):
        call_with_transient_retry(
            fail_permanent,
            model_name="gemini-3.5-flash-lite",
            sleep_fn=sleeps.append,
        )

    assert attempts == 1
    assert sleeps == []


def test_gemini_structured_llm_retries_transient_503(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr("app.llm_provider.time.sleep", sleeps.append)

    settings = Settings(
        llm_api_key="test-key-never-logged",
        llm_model="gemini-3.5-flash-lite",
        llm_timeout_seconds=10.0,
        allowed_origins=["http://localhost:5173"],
    )

    provider = GeminiStructuredLLM(settings)
    fake_runnable = MagicMock()
    fake_runnable.invoke.side_effect = [
        _make_api_error(GoogleAPIError, 503, "temporarily unavailable"),
        _SampleSchema(answer="done"),
    ]
    provider._client = SimpleNamespace(with_structured_output=lambda _schema: fake_runnable)

    output = provider.invoke_structured(
        _SampleSchema,
        "system prompt",
        "user prompt",
        step_name="request_understanding",
    )

    assert output == _SampleSchema(answer="done")
    assert fake_runnable.invoke.call_count == 2
    assert sleeps == [1.0]

"""Stage 3 API tests for GET /health, POST /analyze, validation, errors, CORS, and no logging."""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from app.llm_provider import LLMOutputError, LLMRateLimitError, LLMTimeoutError
from app.main import create_app
from app.routes.analyze import get_configured_llm
from app.schemas import (
    AmbiguityDetectionOutput,
    BriefGenerationOutput,
    ClientQuestionsOutput,
    ExtractedRequirement,
    MissingInfoDetectionOutput,
    RawBriefSection,
    RawDeliverable,
    RawVaguePhrase,
    RequestUnderstandingOutput,
    RequirementExtractionOutput,
)
from tests.conftest import FakeLLM


def _standard_fake_llm() -> FakeLLM:
    return FakeLLM(
        {
            "request_understanding": RequestUnderstandingOutput(
                project_type="Website",
                summary="Client wants a modern website.",
            ),
            "requirement_extraction": RequirementExtractionOutput(
                requirements=[
                    ExtractedRequirement(category="purpose", quote="modern website"),
                ]
            ),
            "ambiguity_detection": AmbiguityDetectionOutput(
                vague_phrases=[RawVaguePhrase(phrase="modern", reason="Subjective style.")]
            ),
            "missing_info_detection": MissingInfoDetectionOutput(),
            "brief_generation": BriefGenerationOutput(
                title="Website Brief",
                overview="Modern website — details to be confirmed.",
                sections=[RawBriefSection(heading="Goal", content="modern website", source_ids=["REQ-001"])],
                deliverables=[RawDeliverable(title="Website", details="Details to be confirmed", source_ids=["REQ-001"])],
            ),
            "client_questions": ClientQuestionsOutput(questions=[]),
        }
    )


def test_health_endpoint_does_not_expose_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "super-secret-do-not-expose")
    monkeypatch.setenv("LLM_MODEL", "gemini-3.5-flash-lite")
    client = TestClient(create_app())

    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["model"] == "gemini-3.5-flash-lite"
    assert body["api_key_configured"] is True
    assert "super-secret-do-not-expose" not in res.text


def test_analyze_validation_rejects_empty_and_over_limit() -> None:
    client = TestClient(create_app())

    for bad in ("", "   \n  "):
        res = client.post("/analyze", json={"request_text": bad})
        assert res.status_code == 422
        assert "paste a project request" in res.json()["error"].lower()

    res_long = client.post("/analyze", json={"request_text": "x" * 5001})
    assert res_long.status_code == 422
    assert "5,000" in res_long.json()["error"]
    assert "xxxxxx" not in res_long.text


def test_analyze_missing_api_key_returns_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setenv("LLM_API_KEY", "")
    client = TestClient(create_app())

    res = client.post("/analyze", json={"request_text": "Build a modern website."})
    assert res.status_code == 503
    body = res.json()
    assert body["code"] == "missing_api_key"
    assert "LLM_API_KEY" in body["error"]


def test_analyze_success_and_never_logs_request_text(caplog: pytest.LogCaptureFixture) -> None:
    secret_client_phrase = "CONFIDENTIAL_PROJECT_TOKEN_98765"
    app = create_app()
    fake = _standard_fake_llm()
    app.dependency_overrides[get_configured_llm] = lambda: fake

    with caplog.at_level(logging.DEBUG):
        client = TestClient(app)
        res = client.post(
            "/analyze",
            json={"request_text": f"Build a modern website for {secret_client_phrase}."},
        )

    assert res.status_code == 200
    data = res.json()
    assert data["project_type"] == "Website"
    assert len(data["unclear_items"]) == 1
    assert data["brief"]["status"] == "Draft"
    assert secret_client_phrase not in caplog.text


def test_analyze_maps_timeout_rate_limit_and_invalid_output() -> None:
    cases = [
        (LLMTimeoutError("The AI service timed out."), 504, "llm_timeout"),
        (LLMRateLimitError("Rate limit reached."), 429, "llm_rate_limit"),
        (LLMOutputError("Invalid output after retrying once."), 502, "llm_invalid_output"),
    ]
    for exc, expected_status, expected_code in cases:
        app = create_app()
        failing_fake = FakeLLM({"request_understanding": exc})
        app.dependency_overrides[get_configured_llm] = lambda f=failing_fake: f
        client = TestClient(app)
        res = client.post("/analyze", json={"request_text": "Build a website."})
        assert res.status_code == expected_status
        assert res.json()["code"] == expected_code


def test_cors_allows_localhost_frontend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173,https://briefready.vercel.app")
    client = TestClient(create_app())

    res = client.options(
        "/analyze",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert res.status_code == 200
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"

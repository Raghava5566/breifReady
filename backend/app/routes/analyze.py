"""BriefReady API routes: GET /health and POST /analyze.

Never logs request_text or API keys.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.config import Settings, get_settings
from app.graph.workflow import run_analysis
from app.llm_provider import (
    LLMOutputError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
    MissingAPIKeyError,
    StructuredLLM,
    get_llm,
)
from app.schemas import AnalyzeRequest, AnalyzeResponse, ErrorResponse, HealthResponse

router = APIRouter()


def get_configured_llm(settings: Settings = Depends(get_settings)) -> StructuredLLM:
    """Dependency providing the configured LLM (overridable in tests via app.dependency_overrides)."""
    return get_llm(settings)


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Return service health and configuration status without exposing secrets."""
    return HealthResponse(
        status="ok",
        model=settings.llm_model,
        api_key_configured=settings.api_key_configured,
    )


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    responses={
        422: {"model": ErrorResponse, "description": "Validation error"},
        429: {"model": ErrorResponse, "description": "LLM rate limit reached"},
        502: {"model": ErrorResponse, "description": "LLM output or provider failure"},
        503: {"model": ErrorResponse, "description": "Missing or invalid API key"},
        504: {"model": ErrorResponse, "description": "LLM request timeout"},
    },
    tags=["analysis"],
)
def analyze_request(
    payload: AnalyzeRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AnalyzeResponse:
    """Run the BriefReady LangGraph analysis workflow on pasted client request text."""
    # Resolve LLM provider inside the handler so MissingAPIKeyError maps cleanly to 503
    # even when the dependency itself is not overridden.
    override = request.app.dependency_overrides.get(get_configured_llm)
    try:
        llm: StructuredLLM = override() if override is not None else get_llm(settings)
        return run_analysis(payload.request_text, llm)
    except MissingAPIKeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"error": str(exc), "code": exc.code},
        ) from exc
    except LLMRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"error": str(exc), "code": exc.code},
        ) from exc
    except LLMTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail={"error": str(exc), "code": exc.code},
        ) from exc
    except LLMOutputError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"error": str(exc), "code": exc.code},
        ) from exc
    except LLMProviderError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"error": str(exc), "code": exc.code},
        ) from exc

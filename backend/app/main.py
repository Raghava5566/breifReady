"""BriefReady FastAPI application entrypoint."""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.routes.analyze import router as analyze_router

# Configure minimal metadata-only logging; never log request bodies or secrets.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("briefready.api")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="BriefReady API",
        version="1.0.0",
        description="Turns vague project requests into clear, evidence-linked, editable briefs.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Build a readable error message without echoing back the full request_text body.
        messages: list[str] = []
        for err in exc.errors():
            raw_msg = err.get("msg", "Invalid request input.")
            cleaned = raw_msg.removeprefix("Value error, ").strip()
            messages.append(cleaned)
        message = " ".join(dict.fromkeys(messages)) or "Invalid request payload."
        logger.warning("Validation rejected request payload (no body logged).")
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"error": message, "code": "validation_error"},
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(
        _request: Request,
        exc: HTTPException,
    ) -> JSONResponse:
        if isinstance(exc.detail, dict) and "error" in exc.detail:
            payload = {
                "error": str(exc.detail["error"]),
                "code": str(exc.detail.get("code", "http_error")),
            }
        else:
            payload = {"error": str(exc.detail), "code": "http_error"}
        return JSONResponse(status_code=exc.status_code, content=payload)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        logger.error("Unhandled server error (%s); request body omitted.", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "An unexpected server error occurred while analysing the request.",
                "code": "internal_error",
            },
        )

    app.include_router(analyze_router)
    return app


app = create_app()

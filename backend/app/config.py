"""BriefReady backend configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Load backend/.env first, then workspace root .env (without overriding real env vars).
_BACKEND_DIR = Path(__file__).resolve().parent.parent
_ROOT_DIR = _BACKEND_DIR.parent
load_dotenv(_BACKEND_DIR / ".env", override=False)
load_dotenv(_ROOT_DIR / ".env", override=False)

DEFAULT_LLM_MODEL = "gemini-3.5-flash-lite"
MAX_REQUEST_CHARS = 5000


@dataclass(frozen=True)
class Settings:
    llm_api_key: str
    llm_model: str
    llm_timeout_seconds: float
    allowed_origins: list[str]
    max_request_chars: int = MAX_REQUEST_CHARS

    @property
    def api_key_configured(self) -> bool:
        key = self.llm_api_key.strip()
        return bool(key) and key != "your_gemini_api_key_here"


def get_settings() -> Settings:
    """Read current environment settings (never logs or exposes secrets)."""
    raw_origins = os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    if not origins:
        origins = ["http://localhost:5173", "http://127.0.0.1:5173"]

    raw_timeout = os.getenv("LLM_TIMEOUT_SECONDS", "45").strip()
    try:
        timeout = max(1.0, float(raw_timeout))
    except ValueError:
        timeout = 45.0

    api_key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", DEFAULT_LLM_MODEL).strip() or DEFAULT_LLM_MODEL

    return Settings(
        llm_api_key=api_key,
        llm_model=model,
        llm_timeout_seconds=timeout,
        allowed_origins=origins,
    )

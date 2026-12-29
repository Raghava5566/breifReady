"""Pydantic v2 schemas for BriefReady API, LLM structured outputs, and verified results."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.config import MAX_REQUEST_CHARS

# Canonical requirement categories to check for every request.
RequirementCategory = Literal[
    "purpose",
    "audience",
    "pages",
    "features",
    "content_provider",
    "deadline_date",
    "budget",
    "definition_of_completion",
    "other",
]

REQUIRED_CATEGORIES: tuple[RequirementCategory, ...] = (
    "purpose",
    "audience",
    "pages",
    "features",
    "content_provider",
    "deadline_date",
    "budget",
    "definition_of_completion",
)

CATEGORY_LABELS: dict[str, str] = {
    "purpose": "Purpose",
    "audience": "Audience",
    "pages": "Pages",
    "features": "Features",
    "content_provider": "Content Provider",
    "deadline_date": "Deadline Date",
    "budget": "Budget",
    "definition_of_completion": "Definition of Completion",
    "other": "Other",
}

ClassificationStatus = Literal["Confirmed", "Unclear", "Missing"]
QuestionPriority = Literal["High", "Medium", "Low"]


# ---------------------------------------------------------------------------
# API Request / Error Schemas
# ---------------------------------------------------------------------------


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_text: str = Field(
        ...,
        description="Raw pasted client project request (1 to 5,000 characters).",
    )

    @field_validator("request_text")
    @classmethod
    def validate_request_text(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Please paste a project request before analysing.")
        if len(value) > MAX_REQUEST_CHARS:
            raise ValueError(
                f"Project request exceeds the {MAX_REQUEST_CHARS:,}-character limit "
                f"(received {len(value):,} characters)."
            )
        return value


class ErrorResponse(BaseModel):
    error: str
    code: str
    detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    model: str
    api_key_configured: bool


# ---------------------------------------------------------------------------
# Internal LLM Structured Output Schemas (Step 1, 2, 3, 5, 6)
# ---------------------------------------------------------------------------


class RequestUnderstandingOutput(BaseModel):
    project_type: str = Field(..., min_length=1, description="Short project type label.")
    summary: str = Field(
        ...,
        min_length=1,
        description="1-2 sentence neutral summary of what the client asked for.",
    )


class ExtractedRequirement(BaseModel):
    category: RequirementCategory = Field(
        ...,
        description="Category matching one of the 8 core brief fields or 'other'.",
    )
    quote: str = Field(
        ...,
        min_length=1,
        description=(
            "Shortest exact quote from the client request that preserves meaning, "
            "including negation words like 'no', 'not', 'without', 'never'."
        ),
    )
    is_negated: bool = Field(
        default=False,
        description="True if the quote explicitly excludes or says something is NOT needed.",
    )
    llm_note: str = Field(
        default="",
        description="Optional short factual note about what this quote covers (never shown in place of client quote for Confirmed items).",
    )


class RequirementExtractionOutput(BaseModel):
    requirements: list[ExtractedRequirement] = Field(default_factory=list)


class RawVaguePhrase(BaseModel):
    phrase: str = Field(
        ...,
        min_length=1,
        description="Exact vague, subjective, or unmeasurable word/phrase from the request.",
    )
    reason: str = Field(
        ...,
        min_length=1,
        description="Why this phrase is vague, subjective, or unmeasurable.",
    )


class RawConflict(BaseModel):
    requirement_ids: list[str] = Field(
        ...,
        min_length=2,
        description="Two or more requirement IDs (e.g., REQ-001, REQ-002) that contradict each other.",
    )
    reason: str = Field(
        ...,
        min_length=1,
        description="Clear explanation of how the requirements conflict.",
    )


class AmbiguityDetectionOutput(BaseModel):
    vague_phrases: list[RawVaguePhrase] = Field(default_factory=list)
    conflicts: list[RawConflict] = Field(default_factory=list)


class RawMissingItem(BaseModel):
    category: RequirementCategory = Field(
        ...,
        description="One of the 8 required categories not stated in the request.",
    )
    reason: str = Field(
        ...,
        min_length=1,
        description="Why this missing detail matters for a clear project brief.",
    )


class MissingInfoDetectionOutput(BaseModel):
    missing_items: list[RawMissingItem] = Field(default_factory=list)


class RawBriefSection(BaseModel):
    heading: str = Field(..., min_length=1)
    content: str = Field(..., min_length=1)
    source_ids: list[str] = Field(
        ...,
        min_length=1,
        description="Verified item IDs (REQ-### or MIS-###) backing this section.",
    )


class RawDeliverable(BaseModel):
    title: str = Field(..., min_length=1)
    details: str = Field(..., min_length=1)
    source_ids: list[str] = Field(
        ...,
        min_length=1,
        description="Verified item IDs (REQ-### or MIS-###) backing this deliverable.",
    )


class BriefGenerationOutput(BaseModel):
    title: str = Field(..., min_length=1)
    overview: str = Field(..., min_length=1)
    sections: list[RawBriefSection] = Field(default_factory=list)
    deliverables: list[RawDeliverable] = Field(default_factory=list)


class RawClientQuestion(BaseModel):
    priority: QuestionPriority
    question: str = Field(..., min_length=1)
    linked_item_ids: list[str] = Field(
        ...,
        min_length=1,
        description="IDs of Unclear or Missing items this question resolves.",
    )
    why_it_matters: str = Field(default="")


class ClientQuestionsOutput(BaseModel):
    questions: list[RawClientQuestion] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Verified Domain & Final API Response Schemas
# ---------------------------------------------------------------------------


class TextSpan(BaseModel):
    start: int = Field(..., ge=0)
    end: int = Field(..., gt=0)


class VerifiedVaguePhrase(BaseModel):
    id: str
    phrase: str
    reason: str
    span: TextSpan | None = None
    verified: bool = True


class VerifiedConflict(BaseModel):
    id: str
    requirement_ids: list[str]
    reason: str


class VerifiedItem(BaseModel):
    """Single Confirmed, Unclear, or Missing item after deterministic Python verification."""

    id: str
    category: RequirementCategory
    category_label: str
    status: ClassificationStatus
    display_text: str
    quote: str | None = None
    span: TextSpan | None = None
    is_negated: bool = False
    reasons: list[str] = Field(default_factory=list)
    overlapping_vague_ids: list[str] = Field(default_factory=list)
    conflict_ids: list[str] = Field(default_factory=list)


class BriefSection(BaseModel):
    id: str
    heading: str
    content: str
    source_ids: list[str]
    has_unresolved_details: bool = False


class DeliverableItem(BaseModel):
    id: str
    title: str
    details: str
    source_ids: list[str]
    status: Literal["Confirmed", "To be confirmed"] = "Confirmed"


class ProjectBrief(BaseModel):
    title: str
    overview: str
    sections: list[BriefSection]
    deliverables: list[DeliverableItem]
    status: Literal["Draft", "Approved"] = "Draft"


class ClientQuestion(BaseModel):
    id: str
    priority: QuestionPriority
    question: str
    linked_item_ids: list[str]
    why_it_matters: str = ""


class AnalyzeResponse(BaseModel):
    original_request: str
    project_type: str
    summary: str
    confirmed_items: list[VerifiedItem]
    unclear_items: list[VerifiedItem]
    missing_items: list[VerifiedItem]
    vague_phrases: list[VerifiedVaguePhrase]
    conflicts: list[VerifiedConflict]
    brief: ProjectBrief
    questions: list[ClientQuestion]
    verification_warnings: list[str] = Field(default_factory=list)
    model_used: str

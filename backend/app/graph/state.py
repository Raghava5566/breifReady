"""Typed shared LangGraph state with deterministic merge helpers."""

from __future__ import annotations

from typing import Annotated, TypedDict

from app.schemas import (
    AmbiguityDetectionOutput,
    ExtractedRequirement,
    MissingInfoDetectionOutput,
    ProjectBrief,
    VerifiedConflict,
    VerifiedItem,
    VerifiedVaguePhrase,
    ClientQuestion,
)


def _merge_warnings(left: list[str], right: list[str]) -> list[str]:
    """Deterministic warning merge preserving first-seen order without duplicates."""
    merged = list(left or [])
    seen = set(merged)
    for item in right or []:
        if item not in seen:
            merged.append(item)
            seen.add(item)
    return merged


def _merge_ambiguity(
    left: AmbiguityDetectionOutput | None,
    right: AmbiguityDetectionOutput | None,
) -> AmbiguityDetectionOutput | None:
    """Deterministic merge for ambiguity detection output."""
    return right if right is not None else left


def _merge_missing(
    left: MissingInfoDetectionOutput | None,
    right: MissingInfoDetectionOutput | None,
) -> MissingInfoDetectionOutput | None:
    """Deterministic merge for missing-info detection output."""
    return right if right is not None else left


class BriefReadyState(TypedDict, total=False):
    """Shared typed state passed through every node in the BriefReady LangGraph."""

    # Input
    original_request: str
    model_used: str

    # Step 1: Request Understanding
    project_type: str
    summary: str

    # Step 2: Requirement Extraction (stable IDs assigned deterministically)
    numbered_requirements: list[tuple[str, ExtractedRequirement]]

    # Step 3: Parallel detection branches (merged deterministically via reducers)
    ambiguity_output: Annotated[AmbiguityDetectionOutput | None, _merge_ambiguity]
    missing_output: Annotated[MissingInfoDetectionOutput | None, _merge_missing]

    # Step 4: Plain Python Verification (NO LLM)
    confirmed_items: list[VerifiedItem]
    unclear_items: list[VerifiedItem]
    missing_items: list[VerifiedItem]
    vague_phrases: list[VerifiedVaguePhrase]
    conflicts: list[VerifiedConflict]

    # Step 5: Brief Generation
    brief: ProjectBrief

    # Step 6: Client Questions
    questions: list[ClientQuestion]

    # Accumulated verification/validation warnings across all nodes
    verification_warnings: Annotated[list[str], _merge_warnings]

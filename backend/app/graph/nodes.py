"""LangGraph node factories for BriefReady.

Each node accepts `BriefReadyState` and returns only the partial state update it owns
so parallel branches merge deterministically without race conditions.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.graph.prompts import (
    AMBIGUITY_SYSTEM_PROMPT,
    BRIEF_SYSTEM_PROMPT,
    EXTRACT_SYSTEM_PROMPT,
    MISSING_SYSTEM_PROMPT,
    QUESTIONS_SYSTEM_PROMPT,
    UNDERSTAND_SYSTEM_PROMPT,
    format_numbered_requirements_context,
    format_open_items_context,
    format_verified_items_context,
    wrap_untrusted_request,
)
from app.graph.state import BriefReadyState
from app.llm_provider import StructuredLLM
from app.schemas import (
    AmbiguityDetectionOutput,
    BriefGenerationOutput,
    ClientQuestionsOutput,
    MissingInfoDetectionOutput,
    RequestUnderstandingOutput,
    RequirementExtractionOutput,
)
from app.verifier import (
    assign_stable_requirement_ids,
    validate_brief,
    validate_questions,
    verify_and_classify,
)

GraphNode = Callable[[BriefReadyState], dict[str, Any]]


def make_understand_request_node(llm: StructuredLLM) -> GraphNode:
    def understand_request(state: BriefReadyState) -> dict[str, Any]:
        request_text = state["original_request"]
        user_prompt = (
            "Analyse the project type and write a brief neutral summary.\n\n"
            f"{wrap_untrusted_request(request_text)}"
        )
        result = llm.invoke_structured(
            RequestUnderstandingOutput,
            UNDERSTAND_SYSTEM_PROMPT,
            user_prompt,
            step_name="request_understanding",
        )
        return {
            "project_type": result.project_type.strip(),
            "summary": result.summary.strip(),
            "model_used": llm.model_name,
        }

    return understand_request


def make_extract_requirements_node(llm: StructuredLLM) -> GraphNode:
    def extract_requirements(state: BriefReadyState) -> dict[str, Any]:
        request_text = state["original_request"]
        user_prompt = (
            "Extract each explicit requirement or exclusion using the shortest exact quote.\n\n"
            f"{wrap_untrusted_request(request_text)}"
        )
        result = llm.invoke_structured(
            RequirementExtractionOutput,
            EXTRACT_SYSTEM_PROMPT,
            user_prompt,
            step_name="requirement_extraction",
        )
        # Assign stable deterministic IDs (REQ-001, REQ-002, ...) before parallel branching.
        numbered = assign_stable_requirement_ids(result.requirements)
        return {"numbered_requirements": numbered}

    return extract_requirements


def make_detect_ambiguity_node(llm: StructuredLLM) -> GraphNode:
    def detect_ambiguity(state: BriefReadyState) -> dict[str, Any]:
        request_text = state["original_request"]
        req_context = format_numbered_requirements_context(state.get("numbered_requirements", []))
        user_prompt = (
            "Identify vague/subjective phrases and conflicting requirement pairs.\n\n"
            f"Extracted requirements:\n{req_context}\n\n"
            f"{wrap_untrusted_request(request_text)}"
        )
        result = llm.invoke_structured(
            AmbiguityDetectionOutput,
            AMBIGUITY_SYSTEM_PROMPT,
            user_prompt,
            step_name="ambiguity_detection",
        )
        return {"ambiguity_output": result}

    return detect_ambiguity


def make_detect_missing_node(llm: StructuredLLM) -> GraphNode:
    def detect_missing(state: BriefReadyState) -> dict[str, Any]:
        request_text = state["original_request"]
        req_context = format_numbered_requirements_context(state.get("numbered_requirements", []))
        user_prompt = (
            "Check all 8 required brief categories and report only those genuinely missing.\n\n"
            f"Extracted requirements:\n{req_context}\n\n"
            f"{wrap_untrusted_request(request_text)}"
        )
        result = llm.invoke_structured(
            MissingInfoDetectionOutput,
            MISSING_SYSTEM_PROMPT,
            user_prompt,
            step_name="missing_info_detection",
        )
        return {"missing_output": result}

    return detect_missing


def verify_and_classify_node(state: BriefReadyState) -> dict[str, Any]:
    """Step 4: Plain Python verification (NO LLM calls)."""
    (
        confirmed_items,
        unclear_items,
        missing_items,
        vague_phrases,
        conflicts,
        warnings,
    ) = verify_and_classify(
        original_request=state["original_request"],
        numbered_requirements=state.get("numbered_requirements", []),
        ambiguity_output=state.get("ambiguity_output") or AmbiguityDetectionOutput(),
        missing_output=state.get("missing_output") or MissingInfoDetectionOutput(),
    )
    return {
        "confirmed_items": confirmed_items,
        "unclear_items": unclear_items,
        "missing_items": missing_items,
        "vague_phrases": vague_phrases,
        "conflicts": conflicts,
        "verification_warnings": warnings,
    }


def make_generate_brief_node(llm: StructuredLLM) -> GraphNode:
    def generate_brief(state: BriefReadyState) -> dict[str, Any]:
        confirmed = state.get("confirmed_items", [])
        unclear = state.get("unclear_items", [])
        missing = state.get("missing_items", [])
        items_context = format_verified_items_context(confirmed, unclear, missing)

        user_prompt = (
            f"Project type: {state.get('project_type', 'Project')}\n"
            f"Summary: {state.get('summary', '')}\n\n"
            f"Verified items (use ONLY these IDs in source_ids):\n{items_context}\n\n"
            f"{wrap_untrusted_request(state['original_request'])}"
        )
        raw_brief = llm.invoke_structured(
            BriefGenerationOutput,
            BRIEF_SYSTEM_PROMPT,
            user_prompt,
            step_name="brief_generation",
        )
        brief, warnings = validate_brief(raw_brief, confirmed, unclear, missing)
        return {
            "brief": brief,
            "verification_warnings": warnings,
        }

    return generate_brief


def make_generate_questions_node(llm: StructuredLLM) -> GraphNode:
    def generate_questions(state: BriefReadyState) -> dict[str, Any]:
        unclear = state.get("unclear_items", [])
        missing = state.get("missing_items", [])
        open_context = format_open_items_context(unclear, missing)

        if not unclear and not missing:
            return {"questions": []}

        user_prompt = (
            "Generate prioritised client questions linked ONLY to these Unclear/Missing IDs:\n"
            f"{open_context}\n\n"
            f"{wrap_untrusted_request(state['original_request'])}"
        )
        raw_questions = llm.invoke_structured(
            ClientQuestionsOutput,
            QUESTIONS_SYSTEM_PROMPT,
            user_prompt,
            step_name="client_questions",
        )
        questions, warnings = validate_questions(raw_questions, unclear, missing)
        return {
            "questions": questions,
            "verification_warnings": warnings,
        }

    return generate_questions

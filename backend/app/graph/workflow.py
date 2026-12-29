"""LangGraph workflow assembly for BriefReady.

Topology:
    START
      -> understand_request
      -> extract_requirements
      -> [detect_ambiguity, detect_missing]   (parallel fan-out)
      -> verify_and_classify                  (deterministic join, plain Python)
      -> generate_brief
      -> generate_questions
      -> END
"""

from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from app.graph.nodes import (
    make_detect_ambiguity_node,
    make_detect_missing_node,
    make_extract_requirements_node,
    make_generate_brief_node,
    make_generate_questions_node,
    make_understand_request_node,
    verify_and_classify_node,
)
from app.graph.state import BriefReadyState
from app.llm_provider import StructuredLLM
from app.schemas import AnalyzeResponse


def build_workflow(llm: StructuredLLM):
    """Compile and return the BriefReady LangGraph StateGraph."""
    builder = StateGraph(BriefReadyState)

    builder.add_node("understand_request", make_understand_request_node(llm))
    builder.add_node("extract_requirements", make_extract_requirements_node(llm))
    builder.add_node("detect_ambiguity", make_detect_ambiguity_node(llm))
    builder.add_node("detect_missing", make_detect_missing_node(llm))
    builder.add_node("verify_and_classify", verify_and_classify_node)
    builder.add_node("generate_brief", make_generate_brief_node(llm))
    builder.add_node("generate_questions", make_generate_questions_node(llm))

    builder.add_edge(START, "understand_request")
    builder.add_edge("understand_request", "extract_requirements")

    # Parallel fan-out
    builder.add_edge("extract_requirements", "detect_ambiguity")
    builder.add_edge("extract_requirements", "detect_missing")

    # Join at plain-Python verification (runs after BOTH parallel branches complete)
    builder.add_edge(["detect_ambiguity", "detect_missing"], "verify_and_classify")

    builder.add_edge("verify_and_classify", "generate_brief")
    builder.add_edge("generate_brief", "generate_questions")
    builder.add_edge("generate_questions", END)

    return builder.compile()


def run_analysis(request_text: str, llm: StructuredLLM) -> AnalyzeResponse:
    """Execute the full BriefReady workflow and return a validated AnalyzeResponse."""
    graph = build_workflow(llm)
    final_state = graph.invoke({"original_request": request_text})

    return AnalyzeResponse(
        original_request=request_text,
        project_type=final_state["project_type"],
        summary=final_state["summary"],
        confirmed_items=final_state.get("confirmed_items", []),
        unclear_items=final_state.get("unclear_items", []),
        missing_items=final_state.get("missing_items", []),
        vague_phrases=final_state.get("vague_phrases", []),
        conflicts=final_state.get("conflicts", []),
        brief=final_state["brief"],
        questions=final_state.get("questions", []),
        verification_warnings=final_state.get("verification_warnings", []),
        model_used=final_state.get("model_used", llm.model_name),
    )

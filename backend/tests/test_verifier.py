"""Stage 1 unit tests for schemas and plain Python verification logic."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import (
    AmbiguityDetectionOutput,
    AnalyzeRequest,
    BriefGenerationOutput,
    ClientQuestionsOutput,
    ExtractedRequirement,
    MissingInfoDetectionOutput,
    RawBriefSection,
    RawClientQuestion,
    RawConflict,
    RawDeliverable,
    RawMissingItem,
    RawVaguePhrase,
)
from app.verifier import (
    assign_stable_requirement_ids,
    expand_leading_negation,
    find_quote_spans,
    match_quote,
    validate_brief,
    validate_questions,
    verify_and_classify,
)


def test_request_validation_rejects_empty_and_over_limit() -> None:
    with pytest.raises(ValidationError):
        AnalyzeRequest(request_text="")
    with pytest.raises(ValidationError):
        AnalyzeRequest(request_text="   \n\t  ")
    with pytest.raises(ValidationError):
        AnalyzeRequest(request_text="a" * 5001)
    assert AnalyzeRequest(request_text="a" * 5000).request_text == "a" * 5000


def test_quote_matching_word_boundaries_spacing_and_smart_quotes() -> None:
    source = 'We need a \u201cmodern\u201d\n   client\u2019s portal for Acme Corp.'

    # Curly quotes and weird whitespace should match and keep ORIGINAL spans.
    span = match_quote(source, '"modern" client\'s portal')
    assert span is not None
    assert source[span.start : span.end] == '\u201cmodern\u201d\n   client\u2019s portal'

    # Partial word must NOT match on word boundaries ("modern" vs "mod", "portal" vs "port").
    assert find_quote_spans(source, "mod") == []
    assert find_quote_spans(source, "port") == []
    assert find_quote_spans("A landing page for dogs", "dog") == []


def test_fake_unmatched_quote_never_confirmed() -> None:
    source = "Build a website for our bakery."
    numbered = assign_stable_requirement_ids(
        [
            ExtractedRequirement(
                category="features",
                quote="online ordering with Stripe checkout",
            )
        ]
    )
    confirmed, unclear, missing, _, _, _ = verify_and_classify(
        source,
        numbered,
        AmbiguityDetectionOutput(),
        MissingInfoDetectionOutput(),
    )
    assert confirmed == []
    assert len(unclear) == 1
    assert unclear[0].status == "Unclear"
    assert unclear[0].span is None
    assert "could not be verified" in unclear[0].reasons[0].lower()
    # Unstated categories become Missing deterministically.
    assert any(item.category == "deadline_date" and item.display_text == "To be confirmed" for item in missing)


def test_overlapping_vague_phrase_forces_unclear() -> None:
    source = "Build a modern website quickly."
    numbered = assign_stable_requirement_ids(
        [
            ExtractedRequirement(category="purpose", quote="modern website"),
            ExtractedRequirement(category="deadline_date", quote="quickly"),
        ]
    )
    ambiguity = AmbiguityDetectionOutput(
        vague_phrases=[
            RawVaguePhrase(phrase="modern", reason="Subjective design style with no visual references."),
            RawVaguePhrase(phrase="quickly", reason="No concrete calendar deadline given."),
        ]
    )
    confirmed, unclear, missing, vague, _, _ = verify_and_classify(
        source,
        numbered,
        ambiguity,
        MissingInfoDetectionOutput(),
    )
    assert confirmed == []
    assert len(unclear) == 2
    assert len(vague) == 2
    assert all(v.verified and v.span is not None for v in vague)
    assert {u.quote for u in unclear} == {"modern website", "quickly"}
    assert all(u.overlapping_vague_ids for u in unclear)

    missing_cats = {m.category for m in missing}
    assert {"audience", "pages", "features", "content_provider", "budget", "definition_of_completion"} <= missing_cats
    assert all(m.quote is None and m.display_text == "To be confirmed" for m in missing)


def test_confirmed_item_uses_exact_client_words_not_paraphrase() -> None:
    source = "Launch a 5-page site by May 15, 2027 with a $4,000 budget."
    numbered = assign_stable_requirement_ids(
        [
            ExtractedRequirement(
                category="pages",
                quote="5-page site",
                llm_note="Client wants five total web pages including navigation.",
            ),
            ExtractedRequirement(
                category="deadline_date",
                quote="May 15, 2027",
                llm_note="Mid-May target completion date.",
            ),
            ExtractedRequirement(
                category="budget",
                quote="$4,000 budget",
                llm_note="Four thousand dollar cap.",
            ),
        ]
    )
    confirmed, unclear, _, _, _, _ = verify_and_classify(
        source,
        numbered,
        AmbiguityDetectionOutput(),
        MissingInfoDetectionOutput(),
    )
    assert unclear == []
    assert [c.display_text for c in confirmed] == ["5-page site", "May 15, 2027", "$4,000 budget"]
    assert all(c.display_text == source[c.span.start : c.span.end] for c in confirmed if c.span)


def test_negation_expansion_and_exclusion_guard() -> None:
    source = "Simple brochure site. No login needed."
    span = match_quote(source, "login needed")
    assert span is not None
    expanded, is_neg = expand_leading_negation(source, span)
    assert is_neg is True
    assert source[expanded.start : expanded.end] == "No login needed"

    numbered = assign_stable_requirement_ids(
        [ExtractedRequirement(category="features", quote="login needed", is_negated=False)]
    )
    confirmed, unclear, missing, _, _, _ = verify_and_classify(
        source,
        numbered,
        AmbiguityDetectionOutput(),
        MissingInfoDetectionOutput(),
    )
    assert unclear == []
    assert len(confirmed) == 1
    assert confirmed[0].quote == "No login needed"
    assert confirmed[0].is_negated is True

    # Brief validator must block a negated item from being emitted as a required feature.
    raw_brief = BriefGenerationOutput(
        title="Brochure Site",
        overview="Simple brochure site.",
        sections=[],
        deliverables=[
            RawDeliverable(
                title="User Login System",
                details="Build authentication and login screens.",
                source_ids=["REQ-001"],
            )
        ],
    )
    brief, warnings = validate_brief(raw_brief, confirmed, unclear, missing)
    assert brief.deliverables == []
    assert any("negated" in w.lower() for w in warnings)


def test_conflicting_requirements_flagged_unclear_deterministically() -> None:
    source = "Start with one page for launch. Also include five pages for the full site."
    numbered = assign_stable_requirement_ids(
        [
            ExtractedRequirement(category="pages", quote="one page"),
            ExtractedRequirement(category="pages", quote="five pages"),
        ]
    )
    # Even when LLM omits the conflict, deterministic page-count conflict guard catches it.
    confirmed, unclear, _, _, conflicts, _ = verify_and_classify(
        source,
        numbered,
        AmbiguityDetectionOutput(),
        MissingInfoDetectionOutput(),
    )
    assert confirmed == []
    assert len(unclear) == 2
    assert len(conflicts) == 1
    assert set(conflicts[0].requirement_ids) == {"REQ-001", "REQ-002"}
    assert all(u.status == "Unclear" and u.conflict_ids for u in unclear)


def test_llm_reported_conflict_marks_all_involved_unclear() -> None:
    source = "Deliver by June 1, 2027. Actually launch before March 1, 2027."
    numbered = assign_stable_requirement_ids(
        [
            ExtractedRequirement(category="deadline_date", quote="June 1, 2027"),
            ExtractedRequirement(category="deadline_date", quote="March 1, 2027"),
        ]
    )
    ambiguity = AmbiguityDetectionOutput(
        conflicts=[RawConflict(requirement_ids=["REQ-001", "REQ-002"], reason="Two different launch deadlines.")]
    )
    confirmed, unclear, _, _, conflicts, _ = verify_and_classify(
        source,
        numbered,
        ambiguity,
        MissingInfoDetectionOutput(),
    )
    assert confirmed == []
    assert len(unclear) == 2
    assert len(conflicts) == 1


def test_validate_brief_rejects_unknown_ids_and_marks_unresolved() -> None:
    source = "Build a 5-page site."
    numbered = assign_stable_requirement_ids(
        [ExtractedRequirement(category="pages", quote="5-page site")]
    )
    confirmed, unclear, missing, _, _, _ = verify_and_classify(
        source,
        numbered,
        AmbiguityDetectionOutput(),
        MissingInfoDetectionOutput(
            missing_items=[RawMissingItem(category="budget", reason="No budget provided.")]
        ),
    )
    budget_missing_id = next(m.id for m in missing if m.category == "budget")

    raw_brief = BriefGenerationOutput(
        title="Website Brief",
        overview="5-page site overview.",
        sections=[
            RawBriefSection(heading="Scope", content="5-page site", source_ids=["REQ-001", "REQ-999"]),
            RawBriefSection(heading="Invented", content="CRM integration", source_ids=["REQ-888"]),
        ],
        deliverables=[
            RawDeliverable(title="Core Pages", details="5-page site", source_ids=["REQ-001"]),
            RawDeliverable(title="Budget Plan", details="Define budget tier", source_ids=[budget_missing_id]),
            RawDeliverable(title="Hallucinated App", details="iOS app", source_ids=["FAKE-1"]),
        ],
    )
    brief, warnings = validate_brief(raw_brief, confirmed, unclear, missing)

    assert len(brief.sections) == 1
    assert brief.sections[0].source_ids == ["REQ-001"]
    assert len(brief.deliverables) == 2
    assert brief.deliverables[0].status == "Confirmed"
    assert brief.deliverables[1].status == "To be confirmed"
    assert "to be confirmed" in brief.deliverables[1].details.lower()
    assert any("REQ-999" in w for w in warnings)
    assert any("FAKE-1" in w for w in warnings)


def test_validate_questions_rejects_confirmed_and_unknown_ids_and_sorts() -> None:
    source = "Build a modern 5-page site."
    numbered = assign_stable_requirement_ids(
        [
            ExtractedRequirement(category="purpose", quote="modern"),
            ExtractedRequirement(category="pages", quote="5-page site"),
        ]
    )
    ambiguity = AmbiguityDetectionOutput(
        vague_phrases=[RawVaguePhrase(phrase="modern", reason="Subjective.")]
    )
    confirmed, unclear, missing, _, _, _ = verify_and_classify(
        source,
        numbered,
        ambiguity,
        MissingInfoDetectionOutput(),
    )
    raw_questions = ClientQuestionsOutput(
        questions=[
            RawClientQuestion(priority="Low", question="What does modern mean?", linked_item_ids=["REQ-001"]),
            RawClientQuestion(priority="High", question="Invalid link to confirmed item", linked_item_ids=["REQ-002"]),
            RawClientQuestion(priority="High", question="Invalid unknown ID", linked_item_ids=["NOPE-1"]),
            RawClientQuestion(
                priority="High",
                question="What is your target deadline?",
                linked_item_ids=[next(m.id for m in missing if m.category == "deadline_date")],
            ),
        ]
    )
    questions, warnings = validate_questions(raw_questions, unclear, missing)

    assert all("REQ-002" not in q.linked_item_ids and "NOPE-1" not in q.linked_item_ids for q in questions)
    assert questions[0].priority == "High"
    assert any("REQ-002" in w for w in warnings)
    assert any("NOPE-1" in w for w in warnings)
    # Every unclear and missing item must be covered by at least one question.
    covered = {lid for q in questions for lid in q.linked_item_ids}
    expected_open = {i.id for i in [*unclear, *missing]}
    assert expected_open <= covered

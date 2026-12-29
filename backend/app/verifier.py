"""Plain Python deterministic verification logic (NO LLM calls).

Responsibilities:
1. Match quotes and vague phrases against the original request on word boundaries,
   normalizing whitespace differences and straight/curly quote marks while preserving
   exact character spans in the ORIGINAL unmodified string.
2. Detect dropped leading negation words (e.g., "no ", "not ", "without ") and
   expand/flag negated requirements so exclusions are never inverted.
3. Force Unclear status when:
   - a quote cannot be matched on word boundaries,
   - a quote overlaps a verified vague phrase span, or
   - a requirement participates in a conflict (neither side is silently resolved).
4. Ensure Confirmed items display the client's exact words from the original text.
5. Deterministically merge parallel ambiguity and missing-info outputs with stable IDs.
6. Validate Brief and Client Question ID references, rejecting unknown IDs, blocking
   negated items from becoming required features, and marking unresolved details
   "To be confirmed".
"""

from __future__ import annotations

import re
from typing import Iterable

from app.schemas import (
    CATEGORY_LABELS,
    REQUIRED_CATEGORIES,
    AmbiguityDetectionOutput,
    BriefGenerationOutput,
    BriefSection,
    ClientQuestion,
    ClientQuestionsOutput,
    DeliverableItem,
    ExtractedRequirement,
    MissingInfoDetectionOutput,
    ProjectBrief,
    TextSpan,
    VerifiedConflict,
    VerifiedItem,
    VerifiedVaguePhrase,
)

# Map curly/typographic quotes and apostrophes to ASCII equivalents for matching.
_QUOTE_NORMALIZATION_MAP: dict[str, str] = {
    "\u2018": "'",  # ‘
    "\u2019": "'",  # ’
    "\u201a": "'",  # ‚
    "\u201b": "'",  # ‛
    "\u201c": '"',  # “
    "\u201d": '"',  # ”
    "\u201e": '"',  # „
    "\u201f": '"',  # ‟
    "\u00a0": " ",  # non-breaking space
}

_LEADING_NEGATION_RE = re.compile(
    r"(?i)(?:^|(?<=[\s,;:(\[{]))"
    r"(do\s+not|does\s+not|don't|doesn't|no|not|without|never|exclude|excluding|skip)\s+$"
)

_INLINE_NEGATION_RE = re.compile(
    r"(?i)\b(no|not|never|without|don't|doesn't|do\s+not|does\s+not|exclude|excluding|none)\b"
)

# Deterministic pattern check for obvious mutually exclusive page counts as a safety net
# in case the LLM misses a contradiction like "one page" vs "five pages".
_WORD_NUMBERS: dict[str, int] = {
    "one": 1,
    "single": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
}

_PAGE_COUNT_RE = re.compile(
    r"(?i)\b(one|single|two|three|four|five|six|seven|eight|nine|ten|\d+)\s*-?\s*pages?\b"
)

_PRIORITY_ORDER = {"High": 0, "Medium": 1, "Low": 2}


def _normalize_char(ch: str) -> str:
    return _QUOTE_NORMALIZATION_MAP.get(ch, ch)


def _normalize_quote_for_pattern(text: str) -> list[str]:
    """Split normalized quote into non-whitespace tokens."""
    replaced = "".join(_normalize_char(ch) for ch in text)
    return [tok for tok in re.split(r"\s+", replaced.strip()) if tok]


def _normalize_source_with_index_map(source: str) -> tuple[str, list[int]]:
    """Build normalized source string (quote marks + whitespace collapsed) and map each
    character position back to its original character index in `source`."""
    norm_chars: list[str] = []
    index_map: list[int] = []
    in_space = False

    for idx, ch in enumerate(source):
        mapped = _normalize_char(ch)
        if mapped.isspace():
            if not in_space and norm_chars:
                norm_chars.append(" ")
                index_map.append(idx)
                in_space = True
        else:
            norm_chars.append(mapped)
            index_map.append(idx)
            in_space = False

    # Trim trailing collapsed space if present.
    if norm_chars and norm_chars[-1] == " ":
        norm_chars.pop()
        index_map.pop()

    return "".join(norm_chars), index_map


def _is_word_char(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _has_word_boundaries(norm_source: str, start: int, end: int) -> bool:
    """Ensure match does not slice through the middle of a word when the boundary char
    itself is a word character."""
    if end <= start:
        return False
    first = norm_source[start]
    last = norm_source[end - 1]
    if _is_word_char(first) and start > 0 and _is_word_char(norm_source[start - 1]):
        return False
    if _is_word_char(last) and end < len(norm_source) and _is_word_char(norm_source[end]):
        return False
    return True


def _original_span_from_norm(
    source: str,
    index_map: list[int],
    norm_start: int,
    norm_end: int,
) -> TextSpan:
    """Translate normalized match range [norm_start, norm_end) back to original text indices."""
    orig_start = index_map[norm_start]
    last_char_orig = index_map[norm_end - 1]
    orig_end = last_char_orig + 1

    # Guard bounds defensively.
    orig_start = max(0, min(orig_start, len(source)))
    orig_end = max(orig_start + 1, min(orig_end, len(source)))
    return TextSpan(start=orig_start, end=orig_end)


def find_quote_spans(source: str, quote: str) -> list[TextSpan]:
    """Find ALL word-boundary matches of `quote` in `source`.

    Allows differences in whitespace (spaces/tabs/newlines) and quote marks (curly vs
    straight). Returns exact character spans inside the unmodified `source` string.
    """
    if not source or not quote:
        return []

    tokens = _normalize_quote_for_pattern(quote)
    if not tokens:
        return []

    # Strip matching outer surrounding quotation marks only if the full quote wasn't found as-is;
    # first try exact tokens as provided.
    norm_source, index_map = _normalize_source_with_index_map(source)
    if not norm_source:
        return []

    pattern = re.compile(r"\s+".join(re.escape(tok) for tok in tokens), re.IGNORECASE)
    spans: list[TextSpan] = []

    for match in pattern.finditer(norm_source):
        s, e = match.start(), match.end()
        if _has_word_boundaries(norm_source, s, e):
            spans.append(_original_span_from_norm(source, index_map, s, e))

    return spans


def match_quote(
    source: str,
    quote: str,
    used_spans: set[tuple[int, int]] | None = None,
) -> TextSpan | None:
    """Find the best word-boundary match for `quote`, preferring unused spans for
    duplicate phrases (e.g., two separate requirements quoting the same phrase)."""
    spans = find_quote_spans(source, quote)
    if not spans:
        return None
    if used_spans:
        for sp in spans:
            if (sp.start, sp.end) not in used_spans:
                return sp
    return spans[0]


def spans_overlap(a: TextSpan, b: TextSpan) -> bool:
    """True if two half-open character spans [start, end) overlap."""
    return a.start < b.end and b.start < a.end


def expand_leading_negation(source: str, span: TextSpan) -> tuple[TextSpan, bool]:
    """If the matched span immediately follows a negation word (e.g. 'no ' before
    'login needed') that the LLM omitted from the quote, expand the span to include it.

    Returns (possibly_expanded_span, is_negated).
    """
    prefix_window_start = max(0, span.start - 25)
    prefix = source[prefix_window_start : span.start]
    neg_match = _LEADING_NEGATION_RE.search(prefix)
    if neg_match:
        new_start = prefix_window_start + neg_match.start(1)
        return TextSpan(start=new_start, end=span.end), True

    matched_text = source[span.start : span.end]
    return span, bool(_INLINE_NEGATION_RE.search(matched_text))


def assign_stable_requirement_ids(
    requirements: list[ExtractedRequirement],
) -> list[tuple[str, ExtractedRequirement]]:
    """Assign deterministic REQ-001, REQ-002, ... IDs in extraction order."""
    return [(f"REQ-{idx:03d}", req) for idx, req in enumerate(requirements, start=1)]


def _extract_page_count(text: str) -> int | None:
    m = _PAGE_COUNT_RE.search(text)
    if not m:
        return None
    raw = m.group(1).lower()
    if raw.isdigit():
        return int(raw)
    return _WORD_NUMBERS.get(raw)


def _detect_deterministic_page_conflicts(
    items: list[VerifiedItem],
    existing_conflicts: list[VerifiedConflict],
) -> list[VerifiedConflict]:
    """Catch obvious numeric page-count contradictions even if the LLM missed them."""
    page_items: list[tuple[VerifiedItem, int]] = []
    for item in items:
        if item.category == "pages" and item.quote and not item.is_negated:
            count = _extract_page_count(item.quote)
            if count is not None:
                page_items.append((item, count))

    distinct_counts = {count for _, count in page_items}
    if len(distinct_counts) <= 1:
        return []

    conflicting_ids = [item.id for item, _ in page_items]
    already_covered = any(
        set(conflicting_ids).issubset(set(c.requirement_ids)) for c in existing_conflicts
    )
    if already_covered:
        return []

    counts_str = ", ".join(str(c) for c in sorted(distinct_counts))
    return [
        VerifiedConflict(
            id=f"CNF-{len(existing_conflicts) + 1:03d}",
            requirement_ids=conflicting_ids,
            reason=f"Conflicting page counts specified ({counts_str} pages).",
        )
    ]


def verify_and_classify(
    original_request: str,
    numbered_requirements: list[tuple[str, ExtractedRequirement]],
    ambiguity_output: AmbiguityDetectionOutput,
    missing_output: MissingInfoDetectionOutput,
) -> tuple[
    list[VerifiedItem],
    list[VerifiedItem],
    list[VerifiedItem],
    list[VerifiedVaguePhrase],
    list[VerifiedConflict],
    list[str],
]:
    """Deterministically verify all quotes, vague phrases, conflicts, and missing categories.

    Returns:
        (confirmed_items, unclear_items, missing_items, vague_phrases, conflicts, warnings)
    """
    warnings: list[str] = []

    # 1. Verify vague phrases against the original request text.
    verified_vague: list[VerifiedVaguePhrase] = []
    seen_vague_spans: set[tuple[int, int]] = set()
    vague_index = 1

    for raw_vague in ambiguity_output.vague_phrases:
        spans = find_quote_spans(original_request, raw_vague.phrase)
        if not spans:
            warnings.append(
                f"Vague phrase '{raw_vague.phrase}' could not be matched verbatim in the request."
            )
            verified_vague.append(
                VerifiedVaguePhrase(
                    id=f"VAG-{vague_index:03d}",
                    phrase=raw_vague.phrase,
                    reason=raw_vague.reason,
                    span=None,
                    verified=False,
                )
            )
            vague_index += 1
            continue

        # Record each verified occurrence if it appears multiple times (deduplicated by span).
        for sp in spans:
            if (sp.start, sp.end) in seen_vague_spans:
                continue
            seen_vague_spans.add((sp.start, sp.end))
            exact_phrase = original_request[sp.start : sp.end]
            verified_vague.append(
                VerifiedVaguePhrase(
                    id=f"VAG-{vague_index:03d}",
                    phrase=exact_phrase,
                    reason=raw_vague.reason,
                    span=sp,
                    verified=True,
                )
            )
            vague_index += 1

    # 2. Match requirements to original request spans & guard leading negation.
    items_by_id: dict[str, VerifiedItem] = {}
    ordered_req_ids: list[str] = []
    used_spans: set[tuple[int, int]] = set()

    for req_id, req in numbered_requirements:
        span = match_quote(original_request, req.quote, used_spans=used_spans)
        reasons: list[str] = []
        is_negated = req.is_negated
        overlapping_vague_ids: list[str] = []

        if span is None:
            status = "Unclear"
            reasons.append("Quote could not be verified word-for-word in the original request.")
            item = VerifiedItem(
                id=req_id,
                category=req.category,
                category_label=CATEGORY_LABELS.get(req.category, req.category),
                status=status,
                display_text=req.quote,
                quote=req.quote,
                span=None,
                is_negated=is_negated,
                reasons=reasons,
                overlapping_vague_ids=[],
                conflict_ids=[],
            )
        else:
            span, detected_neg = expand_leading_negation(original_request, span)
            is_negated = is_negated or detected_neg
            used_spans.add((span.start, span.end))
            exact_quote = original_request[span.start : span.end]

            # Check overlap against every verified vague phrase span.
            for vp in verified_vague:
                if vp.verified and vp.span and spans_overlap(span, vp.span):
                    overlapping_vague_ids.append(vp.id)
                    reasons.append(f'Contains vague phrase "{vp.phrase}": {vp.reason}')

            status = "Unclear" if overlapping_vague_ids else "Confirmed"
            item = VerifiedItem(
                id=req_id,
                category=req.category,
                category_label=CATEGORY_LABELS.get(req.category, req.category),
                status=status,
                # Confirmed items MUST display the client's exact words, never a paraphrase.
                display_text=exact_quote,
                quote=exact_quote,
                span=span,
                is_negated=is_negated,
                reasons=reasons,
                overlapping_vague_ids=overlapping_vague_ids,
                conflict_ids=[],
            )

        items_by_id[req_id] = item
        ordered_req_ids.append(req_id)

    # 3. Validate LLM-detected conflicts & run deterministic page-count conflict guard.
    verified_conflicts: list[VerifiedConflict] = []
    valid_req_ids = set(items_by_id.keys())

    for raw_conflict in ambiguity_output.conflicts:
        # Preserve order while deduplicating IDs.
        dedup_ids: list[str] = []
        for rid in raw_conflict.requirement_ids:
            if rid in valid_req_ids and rid not in dedup_ids:
                dedup_ids.append(rid)
        if len(dedup_ids) < 2:
            warnings.append(
                f"Ignored conflict referencing fewer than 2 valid requirement IDs: {raw_conflict.requirement_ids}"
            )
            continue
        conflict_id = f"CNF-{len(verified_conflicts) + 1:03d}"
        verified_conflicts.append(
            VerifiedConflict(
                id=conflict_id,
                requirement_ids=dedup_ids,
                reason=raw_conflict.reason,
            )
        )

    verified_conflicts.extend(
        _detect_deterministic_page_conflicts(
            [items_by_id[rid] for rid in ordered_req_ids],
            verified_conflicts,
        )
    )

    # Mark ALL conflicting requirements Unclear (never silently resolve).
    for conflict in verified_conflicts:
        for rid in conflict.requirement_ids:
            item = items_by_id[rid]
            item.status = "Unclear"
            if conflict.id not in item.conflict_ids:
                item.conflict_ids.append(conflict.id)
            conflict_note = f"Conflict ({conflict.id}): {conflict.reason}"
            if conflict_note not in item.reasons:
                item.reasons.append(conflict_note)

    # 4. Build Missing items deterministically in canonical category order.
    # A category is considered present if ANY requirement item covers it (Confirmed or Unclear).
    covered_categories = {items_by_id[rid].category for rid in ordered_req_ids}
    llm_missing_reasons: dict[str, str] = {}
    for raw_miss in missing_output.missing_items:
        if raw_miss.category in REQUIRED_CATEGORIES and raw_miss.category not in llm_missing_reasons:
            llm_missing_reasons[raw_miss.category] = raw_miss.reason

    missing_items: list[VerifiedItem] = []
    miss_idx = 1
    for cat in REQUIRED_CATEGORIES:
        if cat in covered_categories:
            continue
        reason = llm_missing_reasons.get(
            cat,
            f"{CATEGORY_LABELS[cat]} was not specified in the request.",
        )
        missing_items.append(
            VerifiedItem(
                id=f"MIS-{miss_idx:03d}",
                category=cat,
                category_label=CATEGORY_LABELS[cat],
                status="Missing",
                display_text="To be confirmed",
                quote=None,
                span=None,
                is_negated=False,
                reasons=[reason],
                overlapping_vague_ids=[],
                conflict_ids=[],
            )
        )
        miss_idx += 1

    # Warn if LLM reported a missing category that already had an extracted quote.
    for cat in llm_missing_reasons:
        if cat in covered_categories:
            warnings.append(
                f"LLM marked '{CATEGORY_LABELS[cat]}' as Missing, but a requirement quote covers it."
            )

    # Partition into Confirmed and Unclear preserving stable ID order.
    confirmed_items = [
        items_by_id[rid] for rid in ordered_req_ids if items_by_id[rid].status == "Confirmed"
    ]
    unclear_items = [
        items_by_id[rid] for rid in ordered_req_ids if items_by_id[rid].status == "Unclear"
    ]

    return (
        confirmed_items,
        unclear_items,
        missing_items,
        verified_vague,
        verified_conflicts,
        warnings,
    )


def _filter_valid_ids(raw_ids: Iterable[str], allowed_ids: set[str]) -> tuple[list[str], list[str]]:
    valid: list[str] = []
    invalid: list[str] = []
    for rid in raw_ids:
        if rid in allowed_ids:
            if rid not in valid:
                valid.append(rid)
        else:
            if rid not in invalid:
                invalid.append(rid)
    return valid, invalid


def validate_brief(
    raw_brief: BriefGenerationOutput,
    confirmed_items: list[VerifiedItem],
    unclear_items: list[VerifiedItem],
    missing_items: list[VerifiedItem],
) -> tuple[ProjectBrief, list[str]]:
    """Validate brief sections and deliverables against verified item IDs.

    - Rejects unknown IDs (never allows hallucinated references).
    - Sections/deliverables with NO valid IDs are dropped.
    - Deliverables referencing any Missing/Unclear item (or no Confirmed non-negated item)
      are marked 'To be confirmed'.
    - Negated requirement items (e.g. 'no login needed') are blocked from becoming
      required deliverables unless phrased as an explicit exclusion.
    """
    warnings: list[str] = []
    all_items: dict[str, VerifiedItem] = {
        item.id: item for item in [*confirmed_items, *unclear_items, *missing_items]
    }
    allowed_ids = set(all_items.keys())

    sections: list[BriefSection] = []
    for raw_sec in raw_brief.sections:
        valid_ids, invalid_ids = _filter_valid_ids(raw_sec.source_ids, allowed_ids)
        if invalid_ids:
            warnings.append(
                f"Brief section '{raw_sec.heading}' referenced unknown ID(s) {invalid_ids}; rejected."
            )
        if not valid_ids:
            warnings.append(
                f"Brief section '{raw_sec.heading}' dropped because it had no valid source IDs."
            )
            continue

        has_unresolved = any(all_items[i].status in ("Unclear", "Missing") for i in valid_ids)
        content = raw_sec.content.strip()
        if has_unresolved and "to be confirmed" not in content.lower():
            if any(all_items[i].status == "Missing" for i in valid_ids):
                content = f"{content} (To be confirmed)"

        sections.append(
            BriefSection(
                id=f"SEC-{len(sections) + 1:03d}",
                heading=raw_sec.heading.strip(),
                content=content,
                source_ids=valid_ids,
                has_unresolved_details=has_unresolved,
            )
        )

    deliverables: list[DeliverableItem] = []
    for raw_del in raw_brief.deliverables:
        valid_ids, invalid_ids = _filter_valid_ids(raw_del.source_ids, allowed_ids)
        if invalid_ids:
            warnings.append(
                f"Deliverable '{raw_del.title}' referenced unknown ID(s) {invalid_ids}; rejected."
            )
        if not valid_ids:
            warnings.append(
                f"Deliverable '{raw_del.title}' dropped because it had no valid source IDs."
            )
            continue

        # Never list a negated requirement (e.g. "No login needed") as a required feature.
        referenced_items = [all_items[i] for i in valid_ids]
        if all(item.is_negated for item in referenced_items):
            combined_text = f"{raw_del.title} {raw_del.details}".lower()
            exclusion_markers = ("no ", "not ", "without", "exclud", "out of scope", "skip")
            if not any(marker in combined_text for marker in exclusion_markers):
                warnings.append(
                    f"Deliverable '{raw_del.title}' dropped because it converted negated requirement(s) {valid_ids} into a required feature."
                )
                continue

        all_confirmed = all(item.status == "Confirmed" for item in referenced_items)
        status = "Confirmed" if all_confirmed else "To be confirmed"
        details = raw_del.details.strip()
        if status == "To be confirmed" and "to be confirmed" not in details.lower():
            details = f"{details} — To be confirmed"

        deliverables.append(
            DeliverableItem(
                id=f"DEL-{len(deliverables) + 1:03d}",
                title=raw_del.title.strip(),
                details=details,
                source_ids=valid_ids,
                status=status,
            )
        )

    brief = ProjectBrief(
        title=raw_brief.title.strip(),
        overview=raw_brief.overview.strip(),
        sections=sections,
        deliverables=deliverables,
        status="Draft",
    )
    return brief, warnings


def validate_questions(
    raw_questions: ClientQuestionsOutput,
    unclear_items: list[VerifiedItem],
    missing_items: list[VerifiedItem],
) -> tuple[list[ClientQuestion], list[str]]:
    """Validate client questions link strictly to Unclear or Missing item IDs.

    - Rejects unknown IDs and Confirmed-only links.
    - Orders questions deterministically: High -> Medium -> Low, then by linked ID.
    - Adds deterministic fallback questions for any Unclear/Missing item left uncovered.
    """
    warnings: list[str] = []
    open_items: dict[str, VerifiedItem] = {item.id: item for item in [*unclear_items, *missing_items]}
    open_ids = set(open_items.keys())

    validated: list[ClientQuestion] = []
    covered_ids: set[str] = set()

    for raw_q in raw_questions.questions:
        valid_ids, invalid_ids = _filter_valid_ids(raw_q.linked_item_ids, open_ids)
        if invalid_ids:
            warnings.append(
                f"Question '{raw_q.question[:60]}' referenced invalid or non-open ID(s) {invalid_ids}; rejected."
            )
        if not valid_ids:
            warnings.append(
                f"Question '{raw_q.question[:60]}' dropped because it did not link to any Unclear or Missing item."
            )
            continue

        covered_ids.update(valid_ids)
        validated.append(
            ClientQuestion(
                id="PENDING",
                priority=raw_q.priority,
                question=raw_q.question.strip(),
                linked_item_ids=valid_ids,
                why_it_matters=raw_q.why_it_matters.strip(),
            )
        )

    # Ensure every Unclear and Missing item has at least one linked question.
    for item in [*unclear_items, *missing_items]:
        if item.id in covered_ids:
            continue
        if item.status == "Missing":
            priority = (
                "High"
                if item.category in ("deadline_date", "budget", "pages", "content_provider")
                else "Medium"
            )
            question = (
                f"Could you confirm the {item.category_label.lower()} for this project? "
                f"(Currently: To be confirmed)"
            )
            why = item.reasons[0] if item.reasons else f"{item.category_label} is missing."
        else:
            priority = "High" if item.conflict_ids else "Medium"
            quote_preview = item.quote or item.display_text
            if item.conflict_ids:
                question = f'Your request includes conflicting details around "{quote_preview}". Which requirement should we follow?'
            else:
                question = f'Could you clarify what you mean specifically by "{quote_preview}"?'
            why = "; ".join(item.reasons) if item.reasons else "Needs concrete clarification."

        validated.append(
            ClientQuestion(
                id="PENDING",
                priority=priority,  # type: ignore[arg-type]
                question=question,
                linked_item_ids=[item.id],
                why_it_matters=why,
            )
        )
        warnings.append(f"Added fallback clarification question for uncovered item {item.id}.")

    # Sort deterministically by priority, then first linked item ID.
    validated.sort(key=lambda q: (_PRIORITY_ORDER[q.priority], q.linked_item_ids[0]))
    for idx, q in enumerate(validated, start=1):
        q.id = f"Q-{idx:03d}"

    return validated, warnings

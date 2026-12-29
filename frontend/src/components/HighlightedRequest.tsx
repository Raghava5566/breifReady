import { FileText, X } from "lucide-react";
import type { ActiveHighlight, TextSpan } from "../types";

interface HighlightedRequestProps {
  text: string;
  activeHighlight: ActiveHighlight | null;
  onClearHighlight: () => void;
}

function mergeSpans(spans: TextSpan[], textLength: number): TextSpan[] {
  const valid = spans
    .map((s) => ({
      start: Math.max(0, Math.min(s.start, textLength)),
      end: Math.max(0, Math.min(s.end, textLength)),
    }))
    .filter((s) => s.end > s.start)
    .sort((a, b) => a.start - b.start || a.end - b.end);

  const merged: TextSpan[] = [];
  for (const span of valid) {
    const prev = merged[merged.length - 1];
    if (prev && span.start <= prev.end) {
      prev.end = Math.max(prev.end, span.end);
    } else {
      merged.push({ ...span });
    }
  }
  return merged;
}

export function HighlightedRequest({
  text,
  activeHighlight,
  onClearHighlight,
}: HighlightedRequestProps) {
  const spans = activeHighlight ? mergeSpans(activeHighlight.spans, text.length) : [];
  const highlightClass =
    activeHighlight?.kind === "confirmed"
      ? "highlight-confirmed highlight-active"
      : activeHighlight?.kind === "vague"
        ? "highlight-vague highlight-active"
        : "highlight-unclear highlight-active";

  const pieces: React.ReactNode[] = [];
  let cursor = 0;
  for (let i = 0; i < spans.length; i++) {
    const sp = spans[i];
    if (sp.start > cursor) {
      pieces.push(<span key={`plain-${i}`}>{text.slice(cursor, sp.start)}</span>);
    }
    pieces.push(
      <mark key={`mark-${i}`} className={highlightClass}>
        {text.slice(sp.start, sp.end)}
      </mark>,
    );
    cursor = sp.end;
  }
  if (cursor < text.length) {
    pieces.push(<span key="tail">{text.slice(cursor)}</span>);
  }

  return (
    <aside className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm lg:sticky lg:top-6">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <FileText className="h-4 w-4 text-slate-600" />
          <h3 className="text-sm font-semibold text-slate-900">Original Request</h3>
        </div>
        {activeHighlight && (
          <button
            type="button"
            onClick={onClearHighlight}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs font-medium text-slate-600 hover:bg-slate-100"
          >
            <X className="h-3 w-3" />
            Clear highlight
          </button>
        )}
      </div>

      {activeHighlight ? (
        <div className="mb-3 rounded-lg border border-indigo-100 bg-indigo-50 px-3 py-2 text-xs text-indigo-900">
          <span className="font-semibold">Highlighted:</span> {activeHighlight.label}
          {spans.length === 0 && (
            <span className="ml-1 text-amber-800">(Quote not found verbatim in original text.)</span>
          )}
        </div>
      ) : (
        <p className="mb-3 text-xs text-slate-500">
          Click any Confirmed item, Unclear item, vague phrase, conflict, or citation badge to highlight its exact quote here.
        </p>
      )}

      <div className="whitespace-pre-wrap break-words rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm leading-relaxed text-slate-800">
        {pieces}
      </div>

      <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-600">
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800">
          Confirmed quote
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 font-medium text-amber-800">
          Unclear / Conflict
        </span>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-orange-200 bg-orange-50 px-2 py-0.5 font-medium text-orange-800">
          Vague phrase
        </span>
      </div>
    </aside>
  );
}

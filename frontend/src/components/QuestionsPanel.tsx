import { Check, Copy, MessageCircleQuestion } from "lucide-react";
import type { ClientQuestion, QuestionPriority } from "../types";

interface QuestionsPanelProps {
  questions: ClientQuestion[];
  onCopyQuestions: () => void;
  copiedQuestions: boolean;
  onClickSourceId: (sourceId: string) => void;
}

const PRIORITY_STYLES: Record<QuestionPriority, string> = {
  High: "border-rose-300 bg-rose-100 text-rose-900",
  Medium: "border-amber-300 bg-amber-100 text-amber-900",
  Low: "border-slate-300 bg-slate-100 text-slate-800",
};

export function QuestionsPanel({
  questions,
  onCopyQuestions,
  copiedQuestions,
  onClickSourceId,
}: QuestionsPanelProps) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MessageCircleQuestion className="h-4 w-4 text-indigo-700" />
          <h3 className="text-sm font-semibold text-slate-900">
            Client Questions ({questions.length})
          </h3>
        </div>
        <button
          type="button"
          onClick={onCopyQuestions}
          className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800 transition hover:bg-indigo-100"
        >
          {copiedQuestions ? (
            <>
              <Check className="h-3.5 w-3.5 text-emerald-700" />
              Copied Questions
            </>
          ) : (
            <>
              <Copy className="h-3.5 w-3.5" />
              Copy Questions
            </>
          )}
        </button>
      </div>

      {questions.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3.5 py-3 text-xs text-slate-500">
          No open clarification questions — every item is confirmed.
        </p>
      ) : (
        <ul className="space-y-2.5">
          {questions.map((q) => (
            <li
              key={q.id}
              className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5"
            >
              <div className="mb-1.5 flex flex-wrap items-center gap-2">
                <span className="font-mono text-[11px] font-semibold text-slate-500">
                  {q.id}
                </span>
                <span
                  className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${PRIORITY_STYLES[q.priority]}`}
                >
                  {q.priority} Priority
                </span>
                <div className="flex flex-wrap gap-1">
                  {q.linked_item_ids.map((lid) => (
                    <button
                      key={lid}
                      type="button"
                      onClick={() => onClickSourceId(lid)}
                      className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] font-medium text-white hover:bg-indigo-700"
                      title={`Jump to linked item ${lid}`}
                    >
                      {lid}
                    </button>
                  ))}
                </div>
              </div>
              <p className="text-sm font-medium text-slate-900">{q.question}</p>
              {q.why_it_matters && (
                <p className="mt-1 text-xs text-slate-600">{q.why_it_matters}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

import { Check, Copy, FileCheck2, PenLine } from "lucide-react";
import type { ProjectBrief } from "../types";

interface BriefEditorProps {
  brief: ProjectBrief;
  onUpdateTitle: (title: string) => void;
  onUpdateOverview: (overview: string) => void;
  onUpdateSection: (sectionId: string, heading: string, content: string) => void;
  onToggleApproved: () => void;
  onCopyBrief: () => void;
  copiedBrief: boolean;
  onClickSourceId: (sourceId: string) => void;
}

export function BriefEditor({
  brief,
  onUpdateTitle,
  onUpdateOverview,
  onUpdateSection,
  onToggleApproved,
  onCopyBrief,
  copiedBrief,
  onClickSourceId,
}: BriefEditorProps) {
  const isApproved = brief.status === "Approved";

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <FileCheck2 className="h-4 w-4 text-indigo-700" />
          <h3 className="text-sm font-semibold text-slate-900">Editable Brief</h3>
          <span
            className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
              isApproved
                ? "border-emerald-300 bg-emerald-100 text-emerald-900"
                : "border-slate-300 bg-slate-100 text-slate-700"
            }`}
          >
            Status: {brief.status}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onToggleApproved}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-semibold transition ${
              isApproved
                ? "border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                : "border-emerald-600 bg-emerald-600 text-white hover:bg-emerald-700"
            }`}
          >
            {isApproved ? (
              <>
                <PenLine className="h-3.5 w-3.5" />
                Return to Draft
              </>
            ) : (
              <>
                <Check className="h-3.5 w-3.5" />
                Mark Approved
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onCopyBrief}
            className="inline-flex items-center gap-1.5 rounded-lg border border-indigo-200 bg-indigo-50 px-3 py-1.5 text-xs font-semibold text-indigo-800 transition hover:bg-indigo-100"
          >
            {copiedBrief ? (
              <>
                <Check className="h-3.5 w-3.5 text-emerald-700" />
                Copied Brief
              </>
            ) : (
              <>
                <Copy className="h-3.5 w-3.5" />
                Copy Brief
              </>
            )}
          </button>
        </div>
      </div>

      <p className="mb-3 text-xs text-slate-500">
        Edit any field below. Any change automatically returns the brief status to <span className="font-semibold">Draft</span>.
      </p>

      <div className="space-y-4">
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-600">Brief Title</label>
          <input
            type="text"
            value={brief.title}
            onChange={(e) => onUpdateTitle(e.target.value)}
            className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs font-medium text-slate-600">Overview</label>
          <textarea
            value={brief.overview}
            onChange={(e) => onUpdateOverview(e.target.value)}
            rows={3}
            className="w-full resize-y rounded-xl border border-slate-300 px-3 py-2 text-sm leading-relaxed text-slate-800 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-100"
          />
        </div>

        {brief.sections.length > 0 && (
          <div className="space-y-3 border-t border-slate-100 pt-3">
            {brief.sections.map((section) => (
              <div
                key={section.id}
                className="rounded-xl border border-slate-200 bg-slate-50/70 p-3.5"
              >
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <input
                    type="text"
                    value={section.heading}
                    onChange={(e) => onUpdateSection(section.id, e.target.value, section.content)}
                    aria-label="Brief section heading"
                    className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-xs font-semibold text-slate-900 focus:border-indigo-500 focus:outline-none"
                  />
                  <div className="flex flex-wrap items-center gap-1.5">
                    {section.has_unresolved_details && (
                      <span className="rounded-full border border-amber-300 bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-900">
                        Contains unresolved details
                      </span>
                    )}
                    {section.source_ids.map((sid) => (
                      <button
                        key={sid}
                        type="button"
                        onClick={() => onClickSourceId(sid)}
                        className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] font-medium text-white hover:bg-indigo-700"
                        title={`Highlight evidence for ${sid}`}
                      >
                        {sid}
                      </button>
                    ))}
                  </div>
                </div>
                <textarea
                  value={section.content}
                  onChange={(e) => onUpdateSection(section.id, section.heading, e.target.value)}
                  rows={2}
                  aria-label={`${section.heading} content`}
                  className="w-full resize-y rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-sm text-slate-800 focus:border-indigo-500 focus:outline-none"
                />
              </div>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}

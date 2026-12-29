import { AlertTriangle, Ban, CheckCircle2, HelpCircle } from "lucide-react";
import type { ActiveHighlight, VerifiedItem } from "../types";

interface RequirementListProps {
  confirmedItems: VerifiedItem[];
  unclearItems: VerifiedItem[];
  missingItems: VerifiedItem[];
  activeHighlightId: string | null;
  onSelectHighlight: (highlight: ActiveHighlight) => void;
}

export function RequirementList({
  confirmedItems,
  unclearItems,
  missingItems,
  activeHighlightId,
  onSelectHighlight,
}: RequirementListProps) {
  const handleSelect = (item: VerifiedItem) => {
    if (!item.span) return;
    onSelectHighlight({
      id: item.id,
      label: `${item.id} (${item.status}) — ${item.category_label}`,
      kind: item.status === "Confirmed" ? "confirmed" : "unclear",
      spans: [item.span],
    });
  };

  return (
    <div className="space-y-5">
      {/* Confirmed */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-700" />
            <h3 className="text-sm font-semibold text-slate-900">Confirmed</h3>
          </div>
          <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-800">
            Confirmed: {confirmedItems.length}
          </span>
        </div>

        {confirmedItems.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3.5 py-3 text-xs text-slate-500">
            No confirmed requirements yet — every extracted statement was vague, conflicting, or unverified.
          </p>
        ) : (
          <ul className="space-y-2.5">
            {confirmedItems.map((item) => {
              const isSelected = activeHighlightId === item.id;
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => handleSelect(item)}
                    className={`w-full rounded-xl border p-3.5 text-left transition ${
                      isSelected
                        ? "border-indigo-500 bg-indigo-50/40 ring-1 ring-indigo-300"
                        : "border-emerald-200 bg-emerald-50/40 hover:border-emerald-400"
                    }`}
                  >
                    <div className="mb-1 flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[11px] font-medium text-white">
                        {item.id}
                      </span>
                      <span className="rounded-full border border-emerald-300 bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-900">
                        Confirmed
                      </span>
                      <span className="text-xs font-medium text-slate-600">
                        {item.category_label}
                      </span>
                      {item.is_negated && (
                        <span className="inline-flex items-center gap-1 rounded-full border border-slate-300 bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-800">
                          <Ban className="h-3 w-3" />
                          Exclusion (not required)
                        </span>
                      )}
                    </div>
                    <p className="text-sm font-medium text-slate-900">
                      &ldquo;{item.display_text}&rdquo;
                    </p>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* Unclear */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 text-amber-700" />
            <h3 className="text-sm font-semibold text-slate-900">Unclear</h3>
          </div>
          <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
            Unclear: {unclearItems.length}
          </span>
        </div>

        {unclearItems.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3.5 py-3 text-xs text-slate-500">
            No unclear or conflicting requirements detected.
          </p>
        ) : (
          <ul className="space-y-2.5">
            {unclearItems.map((item) => {
              const isSelected = activeHighlightId === item.id;
              const isClickable = Boolean(item.span);
              return (
                <li key={item.id}>
                  <button
                    type="button"
                    disabled={!isClickable}
                    onClick={() => handleSelect(item)}
                    className={`w-full rounded-xl border p-3.5 text-left transition ${
                      isSelected
                        ? "border-indigo-500 bg-indigo-50/40 ring-1 ring-indigo-300"
                        : "border-amber-200 bg-amber-50/50 hover:border-amber-400"
                    } disabled:cursor-default disabled:hover:border-amber-200`}
                  >
                    <div className="mb-1 flex flex-wrap items-center gap-2">
                      <span className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[11px] font-medium text-white">
                        {item.id}
                      </span>
                      <span className="rounded-full border border-amber-300 bg-amber-100 px-2 py-0.5 text-[11px] font-semibold text-amber-900">
                        Unclear
                      </span>
                      <span className="text-xs font-medium text-slate-600">
                        {item.category_label}
                      </span>
                      {item.conflict_ids.length > 0 && (
                        <span className="rounded-full border border-rose-300 bg-rose-100 px-2 py-0.5 text-[11px] font-semibold text-rose-900">
                          Conflict
                        </span>
                      )}
                      {!item.span && (
                        <span className="rounded-full border border-slate-300 bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                          Unverified quote
                        </span>
                      )}
                    </div>
                    <p className="text-sm font-medium text-slate-900">
                      &ldquo;{item.display_text}&rdquo;
                    </p>
                    {item.reasons.length > 0 && (
                      <ul className="mt-1.5 space-y-1 text-xs text-amber-950">
                        {item.reasons.map((r, idx) => (
                          <li key={idx}>• {r}</li>
                        ))}
                      </ul>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* Missing */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <HelpCircle className="h-4 w-4 text-slate-600" />
            <h3 className="text-sm font-semibold text-slate-900">Missing</h3>
          </div>
          <span className="rounded-full border border-slate-300 bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-700">
            Missing: {missingItems.length}
          </span>
        </div>

        {missingItems.length === 0 ? (
          <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3.5 py-3 text-xs text-slate-500">
            All 8 core brief categories are addressed in the request.
          </p>
        ) : (
          <ul className="grid gap-2.5 sm:grid-cols-2">
            {missingItems.map((item) => (
              <li
                key={item.id}
                className="rounded-xl border border-slate-200 bg-slate-50 p-3.5"
              >
                <div className="mb-1 flex flex-wrap items-center gap-2">
                  <span className="rounded bg-slate-700 px-1.5 py-0.5 font-mono text-[11px] font-medium text-white">
                    {item.id}
                  </span>
                  <span className="rounded-full border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                    Missing
                  </span>
                </div>
                <p className="text-sm font-semibold text-slate-900">{item.category_label}</p>
                <p className="mt-0.5 text-xs font-medium text-slate-600">To be confirmed</p>
                {item.reasons[0] && (
                  <p className="mt-1 text-xs text-slate-500">{item.reasons[0]}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

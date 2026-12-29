import { ListChecks } from "lucide-react";
import type { DeliverableItem } from "../types";

interface DeliverablesChecklistProps {
  deliverables: DeliverableItem[];
  checkedIds: Set<string>;
  onToggleChecked: (id: string) => void;
  onClickSourceId: (sourceId: string) => void;
}

export function DeliverablesChecklist({
  deliverables,
  checkedIds,
  onToggleChecked,
  onClickSourceId,
}: DeliverablesChecklistProps) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ListChecks className="h-4 w-4 text-indigo-700" />
          <h3 className="text-sm font-semibold text-slate-900">Deliverables Checklist</h3>
        </div>
        <span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-600 tabular-nums">
          {checkedIds.size} / {deliverables.length} checked
        </span>
      </div>

      {deliverables.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3.5 py-3 text-xs text-slate-500">
          No verified deliverables yet — confirm missing or unclear items first.
        </p>
      ) : (
        <ul className="space-y-2.5">
          {deliverables.map((item) => {
            const isChecked = checkedIds.has(item.id);
            const isConfirmed = item.status === "Confirmed";
            return (
              <li
                key={item.id}
                className="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50/60 p-3.5"
              >
                <input
                  type="checkbox"
                  id={`del-${item.id}`}
                  checked={isChecked}
                  onChange={() => onToggleChecked(item.id)}
                  className="mt-1 h-4 w-4 rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <label
                      htmlFor={`del-${item.id}`}
                      className={`cursor-pointer text-sm font-semibold ${
                        isChecked ? "text-slate-400 line-through" : "text-slate-900"
                      }`}
                    >
                      {item.title}
                    </label>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                        isConfirmed
                          ? "border-emerald-300 bg-emerald-100 text-emerald-900"
                          : "border-amber-300 bg-amber-100 text-amber-900"
                      }`}
                    >
                      {item.status}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-600">{item.details}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {item.source_ids.map((sid) => (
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
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

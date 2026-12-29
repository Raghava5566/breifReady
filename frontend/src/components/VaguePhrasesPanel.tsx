import { MessageSquareWarning, Split } from "lucide-react";
import type {
  ActiveHighlight,
  TextSpan,
  VerifiedConflict,
  VerifiedItem,
  VerifiedVaguePhrase,
} from "../types";

interface VaguePhrasesPanelProps {
  vaguePhrases: VerifiedVaguePhrase[];
  conflicts: VerifiedConflict[];
  allItemsById: Map<string, VerifiedItem>;
  activeHighlightId: string | null;
  onSelectHighlight: (highlight: ActiveHighlight) => void;
}

export function VaguePhrasesPanel({
  vaguePhrases,
  conflicts,
  allItemsById,
  activeHighlightId,
  onSelectHighlight,
}: VaguePhrasesPanelProps) {
  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MessageSquareWarning className="h-4 w-4 text-orange-700" />
          <h3 className="text-sm font-semibold text-slate-900">Vague Phrases &amp; Conflicts</h3>
        </div>
        <div className="flex gap-2">
          <span className="rounded-full border border-orange-200 bg-orange-50 px-2.5 py-0.5 text-xs font-semibold text-orange-900">
            Vague: {vaguePhrases.length}
          </span>
          <span className="rounded-full border border-rose-200 bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-900">
            Conflicts: {conflicts.length}
          </span>
        </div>
      </div>

      {conflicts.length > 0 && (
        <div className="mb-4 space-y-2">
          {conflicts.map((conflict) => {
            const spans: TextSpan[] = [];
            for (const rid of conflict.requirement_ids) {
              const item = allItemsById.get(rid);
              if (item?.span) spans.push(item.span);
            }
            const isSelected = activeHighlightId === conflict.id;
            return (
              <button
                key={conflict.id}
                type="button"
                onClick={() =>
                  onSelectHighlight({
                    id: conflict.id,
                    label: `${conflict.id} (Conflict: ${conflict.requirement_ids.join(" vs ")})`,
                    kind: "unclear",
                    spans,
                  })
                }
                className={`w-full rounded-xl border p-3.5 text-left transition ${
                  isSelected
                    ? "border-indigo-500 bg-indigo-50/40 ring-1 ring-indigo-300"
                    : "border-rose-200 bg-rose-50 hover:border-rose-400"
                }`}
              >
                <div className="mb-1 flex flex-wrap items-center gap-2">
                  <Split className="h-3.5 w-3.5 text-rose-700" />
                  <span className="rounded-full border border-rose-300 bg-rose-100 px-2 py-0.5 text-[11px] font-semibold text-rose-900">
                    Conflict
                  </span>
                  <span className="font-mono text-[11px] text-rose-800">
                    {conflict.requirement_ids.join(", ")}
                  </span>
                </div>
                <p className="text-xs text-rose-950">{conflict.reason}</p>
              </button>
            );
          })}
        </div>
      )}

      {vaguePhrases.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-200 bg-slate-50 px-3.5 py-3 text-xs text-slate-500">
          No vague or subjective phrases flagged.
        </p>
      ) : (
        <ul className="space-y-2">
          {vaguePhrases.map((vp) => {
            const isSelected = activeHighlightId === vp.id;
            return (
              <li key={vp.id}>
                <button
                  type="button"
                  disabled={!vp.span}
                  onClick={() => {
                    if (!vp.span) return;
                    onSelectHighlight({
                      id: vp.id,
                      label: `Vague phrase: "${vp.phrase}"`,
                      kind: "vague",
                      spans: [vp.span],
                    });
                  }}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    isSelected
                      ? "border-indigo-500 bg-indigo-50/40 ring-1 ring-indigo-300"
                      : "border-orange-200 bg-orange-50/60 hover:border-orange-400"
                  } disabled:cursor-default disabled:hover:border-orange-200`}
                >
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <span className="rounded-full border border-orange-300 bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-900">
                      Vague phrase
                    </span>
                    <span className="text-sm font-semibold text-slate-900">
                      &ldquo;{vp.phrase}&rdquo;
                    </span>
                    {!vp.verified && (
                      <span className="text-[11px] text-slate-500">(unmatched in text)</span>
                    )}
                  </div>
                  <p className="text-xs text-slate-700">{vp.reason}</p>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

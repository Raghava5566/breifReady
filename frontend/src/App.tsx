import { useMemo, useState } from "react";
import { ShieldCheck, AlertTriangle } from "lucide-react";
import { analyzeRequest } from "./api";
import { BriefEditor } from "./components/BriefEditor";
import { DeliverablesChecklist } from "./components/DeliverablesChecklist";
import { HighlightedRequest } from "./components/HighlightedRequest";
import { QuestionsPanel } from "./components/QuestionsPanel";
import { RequestInput } from "./components/RequestInput";
import { RequirementList } from "./components/RequirementList";
import { VaguePhrasesPanel } from "./components/VaguePhrasesPanel";
import type { ActiveHighlight, AnalyzeResponse, ProjectBrief, VerifiedItem } from "./types";
import { formatBriefForCopy, formatQuestionsForCopy } from "./utils/exportText";

const MAX_REQUEST_CHARS = 5000;

export default function App() {
  const [requestText, setRequestText] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [editableBrief, setEditableBrief] = useState<ProjectBrief | null>(null);
  const [checkedDeliverables, setCheckedDeliverables] = useState<Set<string>>(new Set());
  const [activeHighlight, setActiveHighlight] = useState<ActiveHighlight | null>(null);
  const [copiedBrief, setCopiedBrief] = useState(false);
  const [copiedQuestions, setCopiedQuestions] = useState(false);

  const allItemsById = useMemo(() => {
    const map = new Map<string, VerifiedItem>();
    if (!result) return map;
    for (const item of [
      ...result.confirmed_items,
      ...result.unclear_items,
      ...result.missing_items,
    ]) {
      map.set(item.id, item);
    }
    return map;
  }, [result]);

  const handleAnalyze = async () => {
    setError(null);
    setIsLoading(true);
    setActiveHighlight(null);
    try {
      const response = await analyzeRequest(requestText);
      setResult(response);
      setEditableBrief(response.brief);
      setCheckedDeliverables(new Set());
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Something went wrong while analysing your request.";
      setError(message);
    } finally {
      setIsLoading(false);
    }
  };

  const handleClickSourceId = (sourceId: string) => {
    const item = allItemsById.get(sourceId);
    if (!item) return;
    if (!item.span) {
      setActiveHighlight({
        id: item.id,
        label: `${item.id} (${item.status}) — ${item.category_label}: ${item.display_text}`,
        kind: "unclear",
        spans: [],
      });
      return;
    }
    setActiveHighlight({
      id: item.id,
      label: `${item.id} (${item.status}) — ${item.category_label}`,
      kind: item.status === "Confirmed" ? "confirmed" : "unclear",
      spans: [item.span],
    });
  };

  const handleUpdateTitle = (title: string) => {
    setEditableBrief((prev) => (prev ? { ...prev, title, status: "Draft" } : prev));
  };

  const handleUpdateOverview = (overview: string) => {
    setEditableBrief((prev) => (prev ? { ...prev, overview, status: "Draft" } : prev));
  };

  const handleUpdateSection = (sectionId: string, heading: string, content: string) => {
    setEditableBrief((prev) =>
      prev
        ? {
            ...prev,
            status: "Draft",
            sections: prev.sections.map((s) =>
              s.id === sectionId ? { ...s, heading, content } : s,
            ),
          }
        : prev,
    );
  };

  const handleToggleApproved = () => {
    setEditableBrief((prev) =>
      prev
        ? { ...prev, status: prev.status === "Approved" ? "Draft" : "Approved" }
        : prev,
    );
  };

  const handleToggleDeliverable = (id: string) => {
    setCheckedDeliverables((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleCopyBrief = async () => {
    if (!editableBrief || !result) return;
    const text = formatBriefForCopy(editableBrief, result.project_type, checkedDeliverables);
    await navigator.clipboard.writeText(text);
    setCopiedBrief(true);
    window.setTimeout(() => setCopiedBrief(false), 2000);
  };

  const handleCopyQuestions = async () => {
    if (!result) return;
    const text = formatQuestionsForCopy(result.questions);
    await navigator.clipboard.writeText(text);
    setCopiedQuestions(true);
    window.setTimeout(() => setCopiedQuestions(false), 2000);
  };

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900">BriefReady</h1>
              <p className="text-xs text-slate-500">
                Turn vague project requests into clear, evidence-linked, editable briefs
              </p>
            </div>
          </div>
          {result && (
            <div className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-600">
              Verified with <span className="font-mono text-slate-900">{result.model_used}</span>
            </div>
          )}
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
        <RequestInput
          value={requestText}
          onChange={setRequestText}
          onAnalyze={handleAnalyze}
          isLoading={isLoading}
          error={error}
          maxLength={MAX_REQUEST_CHARS}
        />

        {isLoading && (
          <div className="grid gap-6 lg:grid-cols-12">
            <div className="h-56 animate-pulse rounded-2xl border border-slate-200 bg-white lg:col-span-4" />
            <div className="space-y-4 lg:col-span-8">
              <div className="h-28 animate-pulse rounded-2xl border border-slate-200 bg-white" />
              <div className="h-44 animate-pulse rounded-2xl border border-slate-200 bg-white" />
              <div className="h-44 animate-pulse rounded-2xl border border-slate-200 bg-white" />
            </div>
          </div>
        )}

        {!isLoading && result && editableBrief && (
          <>
            {/* Summary Strip */}
            <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="max-w-3xl">
                  <span className="inline-block rounded-full border border-indigo-200 bg-indigo-50 px-2.5 py-0.5 text-xs font-semibold text-indigo-800">
                    {result.project_type}
                  </span>
                  <p className="mt-2 text-sm leading-relaxed text-slate-700">{result.summary}</p>
                </div>
                <div className="flex flex-wrap gap-2 text-xs font-semibold">
                  <span className="rounded-full border border-emerald-200 bg-emerald-50 px-3 py-1 text-emerald-800">
                    Confirmed: {result.confirmed_items.length}
                  </span>
                  <span className="rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-amber-900">
                    Unclear: {result.unclear_items.length}
                  </span>
                  <span className="rounded-full border border-slate-300 bg-slate-100 px-3 py-1 text-slate-700">
                    Missing: {result.missing_items.length}
                  </span>
                </div>
              </div>

              {result.verification_warnings.length > 0 && (
                <details className="mt-4 rounded-xl border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-xs text-amber-950">
                  <summary className="flex cursor-pointer items-center gap-1.5 font-semibold">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-700" />
                    Verification Guard Notes ({result.verification_warnings.length})
                  </summary>
                  <ul className="mt-2 list-disc space-y-1 pl-5">
                    {result.verification_warnings.map((w, idx) => (
                      <li key={idx}>{w}</li>
                    ))}
                  </ul>
                </details>
              )}
            </section>

            {/* Split View: Original Request beside Results */}
            <div className="grid items-start gap-6 lg:grid-cols-12">
              <div className="lg:col-span-5 xl:col-span-4">
                <HighlightedRequest
                  text={result.original_request}
                  activeHighlight={activeHighlight}
                  onClearHighlight={() => setActiveHighlight(null)}
                />
              </div>

              <div className="space-y-6 lg:col-span-7 xl:col-span-8">
                <RequirementList
                  confirmedItems={result.confirmed_items}
                  unclearItems={result.unclear_items}
                  missingItems={result.missing_items}
                  activeHighlightId={activeHighlight?.id ?? null}
                  onSelectHighlight={setActiveHighlight}
                />

                <VaguePhrasesPanel
                  vaguePhrases={result.vague_phrases}
                  conflicts={result.conflicts}
                  allItemsById={allItemsById}
                  activeHighlightId={activeHighlight?.id ?? null}
                  onSelectHighlight={setActiveHighlight}
                />

                <BriefEditor
                  brief={editableBrief}
                  onUpdateTitle={handleUpdateTitle}
                  onUpdateOverview={handleUpdateOverview}
                  onUpdateSection={handleUpdateSection}
                  onToggleApproved={handleToggleApproved}
                  onCopyBrief={handleCopyBrief}
                  copiedBrief={copiedBrief}
                  onClickSourceId={handleClickSourceId}
                />

                <DeliverablesChecklist
                  deliverables={editableBrief.deliverables}
                  checkedIds={checkedDeliverables}
                  onToggleChecked={handleToggleDeliverable}
                  onClickSourceId={handleClickSourceId}
                />

                <QuestionsPanel
                  questions={result.questions}
                  onCopyQuestions={handleCopyQuestions}
                  copiedQuestions={copiedQuestions}
                  onClickSourceId={handleClickSourceId}
                />
              </div>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

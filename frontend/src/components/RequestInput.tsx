import { AlertCircle, Loader2, Sparkles } from "lucide-react";
import { SAMPLE_REQUESTS } from "../samples";

interface RequestInputProps {
  value: string;
  onChange: (value: string) => void;
  onAnalyze: () => void;
  isLoading: boolean;
  error: string | null;
  maxLength: number;
}

export function RequestInput({
  value,
  onChange,
  onAnalyze,
  isLoading,
  error,
  maxLength,
}: RequestInputProps) {
  const charCount = value.length;
  const isOverLimit = charCount > maxLength;
  const isEmpty = value.trim().length === 0;
  const canSubmit = !isLoading && !isEmpty && !isOverLimit;

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-slate-900">Paste Client Project Request</h2>
          <p className="text-xs text-slate-500">
            Plain text only. No login, uploads, or chat — your text stays in the browser if an error occurs.
          </p>
        </div>
        <div
          className={`rounded-full border px-2.5 py-1 text-xs font-medium tabular-nums ${
            isOverLimit
              ? "border-red-300 bg-red-50 text-red-700"
              : charCount > maxLength * 0.9
                ? "border-amber-300 bg-amber-50 text-amber-800"
                : "border-slate-200 bg-slate-50 text-slate-600"
          }`}
          aria-live="polite"
        >
          {charCount.toLocaleString()} / {maxLength.toLocaleString()} characters
        </div>
      </div>

      <textarea
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder='Paste a client email, message, or rough note (e.g., "Build a modern website quickly.")'
        rows={5}
        disabled={isLoading}
        aria-label="Client project request text"
        className={`w-full resize-y rounded-xl border px-3.5 py-3 text-sm leading-relaxed text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 ${
          isOverLimit
            ? "border-red-400 focus:border-red-500 focus:ring-red-200"
            : "border-slate-300 focus:border-indigo-500 focus:ring-indigo-100"
        } disabled:cursor-not-allowed disabled:bg-slate-50`}
      />

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-slate-500">Try a sample:</span>
        {SAMPLE_REQUESTS.map((sample) => (
          <button
            key={sample.id}
            type="button"
            disabled={isLoading}
            onClick={() => onChange(sample.text)}
            title={sample.description}
            className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700 disabled:opacity-50"
          >
            {sample.label}
          </button>
        ))}
      </div>

      {error && (
        <div
          role="alert"
          className="mt-4 flex items-start gap-2.5 rounded-xl border border-red-200 bg-red-50 px-3.5 py-3 text-sm text-red-800"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-red-600" />
          <div>
            <p className="font-medium">Analysis failed — your text has been kept.</p>
            <p className="mt-0.5 text-xs text-red-700">{error}</p>
          </div>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs text-slate-500">
          {isOverLimit
            ? `Reduce your request by ${(charCount - maxLength).toLocaleString()} characters to analyse.`
            : "Every Confirmed item is verified word-for-word against your original request."}
        </p>

        <button
          type="button"
          onClick={onAnalyze}
          disabled={!canSubmit}
          className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-400 focus:ring-offset-1 disabled:cursor-not-allowed disabled:bg-slate-300 disabled:text-slate-500"
        >
          {isLoading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Analysing...
            </>
          ) : (
            <>
              <Sparkles className="h-4 w-4" />
              Analyse
            </>
          )}
        </button>
      </div>
    </section>
  );
}

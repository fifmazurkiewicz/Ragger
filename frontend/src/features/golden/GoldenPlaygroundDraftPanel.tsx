import { useId, useMemo, useState } from "react";
import type { Fragment } from "../../api/types";
import type { SearchFeedbackVote } from "../search/searchFeedbackStorage";
import {
  buildGoldenPlaygroundDraft,
  downloadGoldenDraftJson,
} from "./buildGoldenPlaygroundDraft";
import { saveGoldenPlaygroundDraft } from "./goldenPlaygroundDraftStorage";
import { langfusePublicKeyConfigured } from "../../lib/langfuseTraceLink";

export function GoldenPlaygroundDraftPanel({
  traceId,
  query,
  queryClass,
  fragments,
  source,
  feedbackVote,
  referenceAnswerHint,
  disabled,
}: {
  traceId: string;
  query: string;
  queryClass: string;
  fragments: Fragment[];
  source: "search" | "answer";
  feedbackVote: SearchFeedbackVote | null;
  referenceAnswerHint?: string;
  disabled?: boolean;
}) {
  const selectId = useId();
  const [rank, setRank] = useState(1);
  const [status, setStatus] = useState<string | null>(null);

  const fragment = useMemo(() => {
    if (!fragments.length) return null;
    return fragments.find((f) => f.rank === rank) ?? fragments[0]!;
  }, [fragments, rank]);

  if (!fragment || !query.trim()) return null;

  const onSave = () => {
    const draft = buildGoldenPlaygroundDraft({
      traceId,
      query,
      queryClass,
      fragment,
      source,
      feedbackVote,
      referenceAnswerHint,
    });
    saveGoldenPlaygroundDraft(draft);
    setStatus(`Zapisano szkic ${draft.case.id} w przeglądarce.`);
  };

  const onDownload = () => {
    const draft = buildGoldenPlaygroundDraft({
      traceId,
      query,
      queryClass,
      fragment,
      source,
      feedbackVote,
      referenceAnswerHint,
    });
    saveGoldenPlaygroundDraft(draft);
    downloadGoldenDraftJson(draft);
    setStatus(
      `Pobrano ${draft.case.id}.json — uzupełnij i dodaj w bench review.`,
    );
  };

  return (
    <div className="mt-3 rounded-lg border border-amber-100 bg-amber-50/80 p-3">
      <p className="text-sm font-medium text-amber-950">Dodaj do golden setu</p>
      <p className="mt-1 text-xs text-amber-900/90">
        UI-05 · szkic kandydata (JSON) do uzupełnienia w{" "}
        <code className="text-[11px]">ragger-bench review</code>.
        {!langfusePublicKeyConfigured() ? (
          <>
            {" "}
            Link Langfuse przy <code className="text-[11px]">
              trace_id
            </code>{" "}
            wymaga <code className="text-[11px]">VITE_LANGFUSE_PUBLIC_KEY</code>{" "}
            (patrz <code className="text-[11px]">.env.example</code>).
          </>
        ) : null}
      </p>
      <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-end">
        <label
          htmlFor={selectId}
          className="flex flex-1 flex-col gap-1 text-sm text-slate-800"
        >
          <span>Dowód (fragment)</span>
          <select
            id={selectId}
            value={rank}
            disabled={disabled}
            onChange={(e) => setRank(Number(e.target.value))}
            className="min-h-11 rounded-lg border border-slate-300 bg-white px-2 text-sm"
          >
            {fragments.map((f) => (
              <option key={f.chunk_id} value={f.rank}>
                #{f.rank} · {f.source.label}{" "}
                {f.page != null ? ` · s. ${f.page}` : ""}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={disabled}
            onClick={onSave}
            className="min-h-11 rounded-lg border border-amber-300 bg-white px-3 text-sm font-medium text-amber-950 hover:bg-amber-100 disabled:opacity-50"
          >
            Zapisz szkic
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={onDownload}
            className="min-h-11 rounded-lg bg-amber-900 px-3 text-sm font-medium text-white hover:bg-amber-800 disabled:opacity-50"
          >
            Pobierz JSON
          </button>
        </div>
      </div>
      {status ? (
        <p className="mt-2 text-xs text-amber-950" role="status">
          {status}
        </p>
      ) : null}
    </div>
  );
}

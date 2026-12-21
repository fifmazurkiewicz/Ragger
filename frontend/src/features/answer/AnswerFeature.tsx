import { useCallback, useId, useState } from "react";
import type { AnswerPayload, Fragment } from "../../api/types";
import { ResultsList } from "../search/ResultsList";
import { ANSWER_PHASE_STATUS, type AnswerPhase } from "./answerLabels";
import { answerSourceAnchorId } from "./answerCitations";
import { AnswerCitedText } from "./AnswerCitedText";
import { AnswerReadAloudPanel } from "./AnswerReadAloudPanel";
import { AnswerTurnTimings } from "./AnswerTurnTimings";
import { TraceIdLine } from "../../components/langfuse/TraceIdLine";
import {
  AnswerAbstainBadge,
  AnswerAbstainCallout,
  AnswerDisambiguationMixedHint,
  AnswerTrailingRefusalHint,
} from "./AnswerAbstainCallout";
import {
  answerAbstainKind,
  answerArticleSurfaceClass,
  answerFragmentsEmptyHint,
  answerSectionTitle,
} from "./answerAbstainPresentation";

export function AnswerFeature({
  query,
  onQueryChange,
  onAnswer,
  answerBusy,
  answerError,
  answerPhase,
  fragments,
  answer,
  answerStreamText,
  traceId,
  answerTimingsMs = {},
  answerDegraded = [],
}: {
  query: string;
  onQueryChange: (value: string) => void;
  onAnswer: () => void;
  answerBusy: boolean;
  answerError: string | null;
  answerPhase: AnswerPhase;
  fragments: Fragment[];
  answer: AnswerPayload | null;
  answerStreamText: string;
  traceId: string | null;
  answerTimingsMs?: Record<string, number>;
  answerDegraded?: string[];
}) {
  const inputId = useId();
  const [activeCitation, setActiveCitation] = useState<number | null>(null);
  const sources = answer?.sources ?? [];

  const onCitationClick = useCallback((citation: number) => {
    setActiveCitation(citation);
    const target = document.getElementById(answerSourceAnchorId(citation));
    target?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }, []);
  const phaseStatus =
    answerPhase === "retrieval" || answerPhase === "generating"
      ? ANSWER_PHASE_STATUS[answerPhase]
      : null;
  const displayText =
    answer?.text || answerStreamText || (answerBusy ? "" : null);
  const showAnswerCard =
    Boolean(displayText) ||
    (answerBusy && answerPhase === "generating") ||
    Boolean(answer);
  const abstainKind = answerAbstainKind(
    answer?.abstain ?? false,
    displayText ?? answer?.text,
  );
  const sectionTitle = answerSectionTitle(abstainKind);
  const fragmentsEmptyHint = answerFragmentsEmptyHint(
    abstainKind,
    fragments.length,
    !answerBusy && abstainKind === "refusal",
  );

  return (
    <section aria-labelledby="answer-heading" className="space-y-6">
      <h2 id="answer-heading" className="text-lg font-medium">
        Zapytaj
      </h2>
      <p className="text-sm text-slate-600">
        Stub API-02: strumień SSE (fragmenty → odpowiedź). Gdy backend prześle
        ramki <code className="text-xs">token</code>, tekst pojawi się na żywo.
      </p>
      <form
        className="flex flex-col gap-3 sm:flex-row sm:items-end"
        onSubmit={(event) => {
          event.preventDefault();
          onAnswer();
        }}
      >
        <label
          className="min-w-0 flex-1 text-sm text-slate-700"
          htmlFor={inputId}
        >
          Pytanie
          <input
            id={inputId}
            type="search"
            value={query}
            onChange={(event) => onQueryChange(event.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-base sm:text-sm disabled:bg-slate-50"
            autoComplete="off"
            disabled={answerBusy}
            aria-busy={answerBusy}
          />
        </label>
        <button
          type="submit"
          disabled={answerBusy || !query.trim()}
          className="min-h-11 shrink-0 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
        >
          {answerBusy ? "Odpowiadam…" : "Odpowiedz"}
        </button>
      </form>

      {answerBusy && phaseStatus ? (
        <p className="text-sm text-slate-600" role="status" aria-live="polite">
          {phaseStatus}
        </p>
      ) : null}

      {answerError ? (
        <div
          className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900"
          role="alert"
        >
          <p className="font-medium">Nie udało się uzyskać odpowiedzi</p>
          <p className="mt-1 text-red-800">{answerError}</p>
          <p className="mt-2 text-xs text-red-700">
            Sprawdź backend i indeks, potem spróbuj ponownie.
          </p>
        </div>
      ) : null}

      <ResultsList
        fragments={fragments}
        citationAnchors={fragments.length > 0}
        highlightedCitation={activeCitation}
        emptyHint={
          fragmentsEmptyHint ??
          (answerBusy && answerPhase === "retrieval"
            ? "Oczekiwanie na fragmenty…"
            : "Uruchom odpowiedź, aby zobaczyć fragmenty źródłowe z retrievalu.")
        }
      />

      {showAnswerCard ? (
        <article
          className={`rounded-xl border p-4 shadow-sm ${answerArticleSurfaceClass(abstainKind)}`}
          aria-labelledby="answer-text-heading"
          aria-busy={answerBusy && answerPhase === "generating"}
        >
          <div className="flex flex-wrap items-center gap-2">
            <h3 id="answer-text-heading" className="text-sm font-semibold">
              {sectionTitle}
            </h3>
            {answer?.stub ? (
              <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                stub API-02
              </span>
            ) : null}
            <AnswerAbstainBadge kind={abstainKind} />
            {answerBusy && answerPhase === "generating" && !displayText ? (
              <span className="text-xs text-slate-500">…</span>
            ) : null}
          </div>
          <AnswerAbstainCallout
            kind={abstainKind}
            fragmentCount={fragments.length}
          />
          <AnswerDisambiguationMixedHint answerText={displayText} />
          <AnswerTrailingRefusalHint
            answerText={displayText}
            fragmentCount={fragments.length}
          />
          {displayText ? (
            <>
              <AnswerCitedText
                text={displayText}
                sources={sources}
                attribution={answer?.attribution}
                fragments={fragments}
                activeCitation={activeCitation}
                onCitationClick={onCitationClick}
                className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-900"
              />
              <AnswerReadAloudPanel
                text={displayText}
                sources={sources}
                fragments={fragments}
                onLocatorClick={
                  sources.length > 0 ? onCitationClick : undefined
                }
                disabled={answerBusy && answerPhase === "generating"}
              />
            </>
          ) : (
            <p className="mt-2 text-sm text-slate-500" role="status">
              Oczekiwanie na treść odpowiedzi…
            </p>
          )}
          <AnswerTurnTimings
            timings={answer?.timings_ms ?? answerTimingsMs}
            degraded={answer?.degraded ?? answerDegraded}
          />
          {traceId ? (
            <TraceIdLine
              traceId={traceId}
              wrapCode
              className="mt-3 text-xs text-slate-500"
            />
          ) : null}
        </article>
      ) : null}
    </section>
  );
}

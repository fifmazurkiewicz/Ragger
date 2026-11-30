import { useId } from "react";
import { PlainText } from "../../components/PlainText";
import type { AnswerPayload, Fragment } from "../../api/types";
import { ResultsList } from "../search/ResultsList";

export function AnswerFeature({
  query,
  onQueryChange,
  onAnswer,
  answerBusy,
  answerError,
  fragments,
  answer,
  traceId,
}: {
  query: string;
  onQueryChange: (value: string) => void;
  onAnswer: () => void;
  answerBusy: boolean;
  answerError: string | null;
  fragments: Fragment[];
  answer: AnswerPayload | null;
  traceId: string | null;
}) {
  const inputId = useId();

  return (
    <section aria-labelledby="answer-heading" className="space-y-6">
      <h2 id="answer-heading" className="text-lg font-medium">
        Zapytaj
      </h2>
      <p className="text-sm text-slate-600">
        Stub API-02: najpierw fragmenty retrievalu, potem odpowiedź (
        <code className="text-xs">SSE</code>).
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
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-base sm:text-sm"
            autoComplete="off"
          />
        </label>
        <button
          type="submit"
          disabled={answerBusy}
          className="min-h-11 shrink-0 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
        >
          {answerBusy ? "Odpowiadam…" : "Odpowiedz"}
        </button>
      </form>

      {answerError ? (
        <p className="text-sm text-red-700" role="alert">
          {answerError}
        </p>
      ) : null}

      <ResultsList
        fragments={fragments}
        emptyHint="Uruchom odpowiedź, aby zobaczyć fragmenty źródłowe z retrievalu."
      />

      {answer ? (
        <article
          className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
          aria-labelledby="answer-text-heading"
        >
          <div className="flex flex-wrap items-center gap-2">
            <h3 id="answer-text-heading" className="text-sm font-semibold">
              Odpowiedź
            </h3>
            {answer.stub ? (
              <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900">
                stub API-02
              </span>
            ) : null}
            {answer.abstain ? (
              <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
                abstain
              </span>
            ) : null}
          </div>
          <PlainText
            text={answer.text}
            className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-900"
          />
          {traceId ? (
            <p className="mt-3 text-xs text-slate-500">
              trace_id: <code>{traceId}</code>
            </p>
          ) : null}
        </article>
      ) : null}
    </section>
  );
}

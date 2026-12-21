import { useCallback, useId, useState } from "react";
import type {
  AnswerPayload,
  ConversationDetail,
  ConversationSummary,
  ConversationTurn,
  DrexRejectedItem,
  Fragment,
  SearchTrace,
} from "../../api/types";
import { TraceIdLine } from "../../components/langfuse/TraceIdLine";
import { SearchStageTrace } from "../../components/search/SearchStageTrace";
import { ResultsList } from "../search/ResultsList";
import { SearchEvaluationPanel } from "../search/SearchEvaluationPanel";
import { AnswerCitedText } from "../answer/AnswerCitedText";
import { AnswerReadAloudPanel } from "../answer/AnswerReadAloudPanel";
import { ANSWER_PHASE_STATUS, type AnswerPhase } from "../answer/answerLabels";
import { answerSourceAnchorId } from "../answer/answerCitations";
import { AnswerTurnTimings } from "../answer/AnswerTurnTimings";
import { buildChatTurnDebugJson } from "./chatTurnDebug";
import type { AuthSession } from "../auth/useAuthSession";
import { RetrievalAclContext } from "../auth/RetrievalAclContext";
import { PersistentDetails } from "../../components/ui/PersistentDetails";
import { DETAILS_STORAGE_KEYS } from "../../components/ui/detailsStorage";
import {
  AnswerAbstainBadge,
  AnswerAbstainCallout,
  AnswerDisambiguationMixedHint,
  AnswerTrailingRefusalHint,
} from "../answer/AnswerAbstainCallout";
import {
  answerAbstainKind,
  answerArticleSurfaceClass,
  answerFragmentsEmptyHint,
} from "../answer/answerAbstainPresentation";
import { QueryPipelineSettingsPanel } from "../search/QueryPipelineSettingsPanel";
import {
  isPipelineValid,
  type QueryPipelineSettings,
} from "../search/queryPipelineSettings";

function formatUpdatedAt(iso: string): string {
  try {
    return new Date(iso).toLocaleString("pl-PL", {
      dateStyle: "short",
      timeStyle: "short",
    });
  } catch {
    return iso;
  }
}

function TurnBlock({
  turn,
  live,
  liveText,
  liveAnswer,
  liveFragments,
  liveTraceId,
  liveRewritten,
  liveTimings,
  liveDegraded,
  activeCitation,
  onCitationClick,
  answerBusy,
  answerPhase,
}: {
  turn?: ConversationTurn;
  live?: boolean;
  liveText?: string | null;
  liveAnswer?: AnswerPayload | null;
  liveFragments?: Fragment[];
  liveTraceId?: string | null;
  liveRewritten?: string | null;
  liveTimings?: Record<string, number>;
  liveDegraded?: string[];
  activeCitation: number | null;
  onCitationClick: (n: number) => void;
  answerBusy?: boolean;
  answerPhase?: AnswerPhase;
}) {
  const question = turn?.question;
  const answerText = live ? (liveText ?? liveAnswer?.text ?? "") : turn?.answer;
  const traceId = live ? liveTraceId : turn?.trace_id;
  const fragments = live ? (liveFragments ?? []) : [];
  const sources = live ? (liveAnswer?.sources ?? []) : [];
  const abstainFlag = live
    ? (liveAnswer?.abstain ?? false)
    : (turn?.abstain ?? false);
  const abstainKind = answerAbstainKind(abstainFlag, answerText);
  const surfaceClass = answerArticleSurfaceClass(abstainKind);

  return (
    <article
      className={`space-y-2 rounded-xl border p-4 shadow-sm ${surfaceClass}`}
    >
      {question ? (
        <p className="rounded-lg bg-slate-900 px-3 py-2 text-sm text-white">
          {question}
        </p>
      ) : null}
      {liveRewritten ? (
        <p className="text-xs text-slate-600">
          Zapytanie po rewrite:{" "}
          <span className="font-mono text-slate-800">{liveRewritten}</span>
        </p>
      ) : null}
      {live && answerBusy && answerPhase === "retrieval" ? (
        <p className="text-sm text-slate-600" role="status">
          {ANSWER_PHASE_STATUS.retrieval}
        </p>
      ) : null}
      {abstainKind !== "none" ? (
        <div className="flex flex-wrap items-center gap-2">
          <AnswerAbstainBadge kind={abstainKind} />
        </div>
      ) : null}
      <AnswerAbstainCallout
        kind={abstainKind}
        fragmentCount={fragments.length}
      />
      <AnswerDisambiguationMixedHint answerText={answerText} />
      <AnswerTrailingRefusalHint
        answerText={answerText}
        fragmentCount={fragments.length}
      />
      {answerText || (live && answerBusy) ? (
        <>
          {live && sources.length > 0 ? (
            <AnswerCitedText
              text={answerText ?? ""}
              sources={sources}
              attribution={liveAnswer?.attribution}
              fragments={fragments}
              activeCitation={activeCitation}
              onCitationClick={onCitationClick}
              className="whitespace-pre-wrap text-sm leading-relaxed text-slate-900"
            />
          ) : (
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-900">
              {answerText || (live && answerBusy ? "…" : "—")}
            </p>
          )}
          {answerText ? (
            <AnswerReadAloudPanel
              text={answerText}
              sources={sources}
              fragments={fragments}
              onLocatorClick={sources.length > 0 ? onCitationClick : undefined}
              disabled={Boolean(
                live && answerBusy && answerPhase === "generating",
              )}
            />
          ) : null}
        </>
      ) : (
        <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-900">
          —
        </p>
      )}
      {live && liveAnswer?.stub ? (
        <span
          className="inline-block rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-900"
          title="Wewnętrzny tryb stub API-02"
        >
          Odpowiedź testowa
        </span>
      ) : null}
      {live ? (
        <AnswerTurnTimings
          timings={liveTimings ?? {}}
          degraded={liveDegraded ?? []}
        />
      ) : null}
      {traceId ? (
        <TraceIdLine
          traceId={traceId}
          wrapCode
          className="text-xs text-slate-500"
        />
      ) : null}
    </article>
  );
}

export function ChatAnswerFeature({
  conversations,
  conversationsLoading,
  conversationsError,
  activeConversationId,
  conversationDetail,
  conversationDetailLoading,
  onNewConversation,
  onSelectConversation,
  onDeleteConversation,
  query,
  onQueryChange,
  onAnswer,
  queryPipeline,
  onQueryPipelineChange,
  answerStreamTokens,
  onAnswerStreamTokensChange,
  answerBusy,
  answerError,
  answerPhase,
  fragments,
  answer,
  answerStreamText,
  traceId,
  answerQueryClass,
  answerRewrittenQuery,
  answerTimingsMs,
  answerDegraded,
  pendingQuestion,
  diagnosticMode = false,
  onDiagnosticModeChange,
  answerSearchTrace = null,
  answerDrexRejected = [],
  auth,
}: {
  auth: Pick<AuthSession, "status" | "user">;
  conversations: ConversationSummary[];
  conversationsLoading: boolean;
  conversationsError: string | null;
  activeConversationId: string | null;
  conversationDetail: ConversationDetail | null;
  conversationDetailLoading: boolean;
  onNewConversation: () => void;
  onSelectConversation: (id: string) => void;
  onDeleteConversation: (id: string) => void;
  query: string;
  onQueryChange: (value: string) => void;
  onAnswer: () => void;
  queryPipeline: QueryPipelineSettings;
  onQueryPipelineChange: (next: QueryPipelineSettings) => void;
  answerStreamTokens: boolean;
  onAnswerStreamTokensChange: (enabled: boolean) => void;
  answerBusy: boolean;
  answerError: string | null;
  answerPhase: AnswerPhase;
  fragments: Fragment[];
  answer: AnswerPayload | null;
  answerStreamText: string;
  traceId: string | null;
  answerQueryClass: string;
  answerRewrittenQuery: string | null;
  answerTimingsMs: Record<string, number>;
  answerDegraded: string[];
  pendingQuestion: string | null;
  diagnosticMode?: boolean;
  onDiagnosticModeChange?: (enabled: boolean) => void;
  answerSearchTrace?: SearchTrace | null;
  answerDrexRejected?: DrexRejectedItem[];
}) {
  const inputId = useId();
  const [activeCitation, setActiveCitation] = useState<number | null>(null);

  const onCitationClick = useCallback((citation: number) => {
    setActiveCitation(citation);
    const target = document.getElementById(answerSourceAnchorId(citation));
    target?.scrollIntoView?.({ behavior: "smooth", block: "nearest" });
  }, []);

  const streamingText =
    answer?.text || answerStreamText || (answerBusy ? "" : null);
  const goldenDraftQuery =
    pendingQuestion ?? conversationDetail?.items.at(-1)?.question ?? "";
  const resolvedTimings = {
    ...answerTimingsMs,
    ...(answer?.timings_ms ?? {}),
  };
  const resolvedDegraded = [...answerDegraded, ...(answer?.degraded ?? [])];
  const hasOperatorTimings =
    Object.keys(resolvedTimings).length > 0 || resolvedDegraded.length > 0;
  const showCitationCard =
    !answerBusy && (answer?.sources?.length ?? 0) > 0 && fragments.length > 0;
  const showOperatorPanel =
    !answerBusy &&
    (showCitationCard ||
      hasOperatorTimings ||
      fragments.length > 0 ||
      Boolean(traceId && (answer || answerStreamText)));
  const liveAbstainKind = answerAbstainKind(
    answer?.abstain ?? false,
    streamingText ?? answer?.text,
  );
  const fragmentsEmptyHint = answerFragmentsEmptyHint(
    liveAbstainKind,
    fragments.length,
    !answerBusy && liveAbstainKind === "refusal",
  );

  return (
    <section aria-labelledby="chat-heading" className="space-y-4">
      <h2 id="chat-heading" className="text-lg font-medium">
        Rozmowy
      </h2>
      <p className="text-sm text-slate-600">
        Wróć do wcześniejszej rozmowy albo rozpocznij nową. Odpowiedzi pokazują
        źródła, gdy są dostępne.
      </p>
      <RetrievalAclContext auth={auth} />
      <div className="grid gap-4 lg:grid-cols-[minmax(12rem,16rem)_1fr]">
        <aside
          className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm"
          aria-label="Lista rozmów"
        >
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="min-h-11 flex-1 rounded-lg bg-slate-900 px-3 text-sm font-medium text-white"
              onClick={onNewConversation}
            >
              Nowa
            </button>
            <button
              type="button"
              disabled={!activeConversationId}
              className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm disabled:opacity-50"
              onClick={() =>
                activeConversationId &&
                onDeleteConversation(activeConversationId)
              }
            >
              Usuń
            </button>
          </div>
          {conversationsLoading ? (
            <p className="mt-3 text-sm text-slate-600" role="status">
              Ładowanie listy…
            </p>
          ) : null}
          {conversationsError ? (
            <p className="mt-3 text-sm text-red-700" role="alert">
              {conversationsError}
            </p>
          ) : null}
          <ul className="mt-3 max-h-80 space-y-1 overflow-y-auto">
            {conversations.length === 0 && !conversationsLoading ? (
              <li className="text-sm text-slate-500" role="status">
                Brak rozmów — utwórz lub wyślij pytanie.
              </li>
            ) : (
              conversations.map((row) => {
                const selected = row.conversation_id === activeConversationId;
                return (
                  <li key={row.conversation_id}>
                    <button
                      type="button"
                      aria-current={selected ? "true" : undefined}
                      className={`min-h-11 w-full rounded-lg px-2 py-2 text-left text-sm ${
                        selected
                          ? "bg-slate-900 text-white"
                          : "hover:bg-slate-50 text-slate-800"
                      }`}
                      onClick={() => onSelectConversation(row.conversation_id)}
                    >
                      <span className="line-clamp-2 font-medium">
                        {row.title}
                      </span>
                      <span
                        className={`mt-0.5 block text-xs ${
                          selected ? "text-slate-300" : "text-slate-500"
                        }`}
                      >
                        {row.turns} tur · {formatUpdatedAt(row.updated_at)}
                      </span>
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </aside>
        <div className="min-w-0 space-y-4">
          <div
            className="max-h-[28rem] space-y-3 overflow-y-auto rounded-xl border border-slate-100 bg-slate-50 p-3"
            aria-label="Wątek rozmowy"
          >
            {conversationDetailLoading && !conversationDetail ? (
              <p className="text-sm text-slate-600" role="status">
                Ładowanie rozmowy…
              </p>
            ) : null}
            {conversationDetail?.items.map((turn) => (
              <TurnBlock
                key={turn.seq}
                turn={turn}
                live={false}
                activeCitation={activeCitation}
                onCitationClick={onCitationClick}
              />
            ))}
            {answerBusy ? (
              <TurnBlock
                live
                turn={
                  pendingQuestion
                    ? {
                        seq: 0,
                        question: pendingQuestion,
                        answer: "",
                        abstain: false,
                        trace_id: null,
                        created_at: "",
                      }
                    : undefined
                }
                answerBusy={answerBusy}
                answerPhase={answerPhase}
                liveText={streamingText}
                liveAnswer={answer}
                liveFragments={fragments}
                liveTraceId={traceId}
                liveRewritten={answerRewrittenQuery}
                liveTimings={answerTimingsMs}
                liveDegraded={answerDegraded}
                activeCitation={activeCitation}
                onCitationClick={onCitationClick}
              />
            ) : null}
          </div>
          <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={answerStreamTokens}
              disabled={answerBusy}
              onChange={(event) =>
                onAnswerStreamTokensChange(event.target.checked)
              }
            />
            Stream tokenów (SSE)
          </label>
          {onDiagnosticModeChange ? (
            <label className="flex cursor-pointer items-center gap-2 text-sm text-slate-700">
              <input
                type="checkbox"
                checked={diagnosticMode}
                disabled={answerBusy}
                onChange={(event) =>
                  onDiagnosticModeChange(event.target.checked)
                }
              />
              <span title="Wewnętrzny ślad diagnostyczny IDX-07">
                Tryb diagnostyczny
              </span>
            </label>
          ) : null}
          <QueryPipelineSettingsPanel
            settings={queryPipeline}
            onChange={onQueryPipelineChange}
          />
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
              disabled={
                answerBusy || !query.trim() || !isPipelineValid(queryPipeline)
              }
              className="min-h-11 shrink-0 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
            >
              {answerBusy ? "Odpowiadam…" : "Odpowiedz"}
            </button>
          </form>
          {showCitationCard ? (
            <PersistentDetails
              storageKey={DETAILS_STORAGE_KEYS.answerBody}
              className="rounded-xl border border-slate-200 bg-white px-4 py-1 shadow-sm"
              defaultOpen
              summary={
                <span className="font-semibold text-slate-900">Odpowiedź</span>
              }
            >
              <div className="pb-3">
                <AnswerCitedText
                  text={streamingText ?? ""}
                  sources={answer?.sources ?? []}
                  attribution={answer?.attribution}
                  fragments={fragments}
                  activeCitation={activeCitation}
                  onCitationClick={onCitationClick}
                  className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-900"
                />
                <AnswerReadAloudPanel
                  text={streamingText ?? ""}
                  sources={answer?.sources ?? []}
                  fragments={fragments}
                  onLocatorClick={onCitationClick}
                />
              </div>
            </PersistentDetails>
          ) : null}
          {answerError ? (
            <div
              className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-900"
              role="alert"
            >
              <p className="font-medium">Nie udało się uzyskać odpowiedzi</p>
              <p className="mt-1 text-red-800">{answerError}</p>
              <p className="mt-2 text-xs text-red-700">
                Spróbuj ponownie. Jeśli problem nie ustąpi, sprawdź dostęp do
                konta.
              </p>
            </div>
          ) : null}
          <ResultsList
            fragments={fragments}
            heading="Dokumenty"
            storageKeyPrefix="answer"
            citationAnchors={fragments.length > 0}
            highlightedCitation={activeCitation}
            emptyHint={
              fragmentsEmptyHint ??
              (answerBusy && answerPhase === "retrieval"
                ? "Oczekiwanie na fragmenty…"
                : "Fragmenty źródeł z bieżącej tury.")
            }
          />
          {diagnosticMode && answerSearchTrace ? (
            <SearchStageTrace
              trace={answerSearchTrace}
              drexRejected={answerDrexRejected}
            />
          ) : null}
          {showOperatorPanel ? (
            <PersistentDetails
              storageKey={DETAILS_STORAGE_KEYS.answerOperator}
              className="rounded-xl border border-slate-200 bg-white px-4 py-1 shadow-sm"
              summary={
                <span className="flex min-w-0 flex-wrap items-center gap-2">
                  <span className="font-semibold text-slate-900">Czasy</span>
                  <AnswerTurnTimings
                    timings={resolvedTimings}
                    degraded={resolvedDegraded}
                    compact
                  />
                </span>
              }
            >
              <div className="pb-3">
                <h3 className="text-sm font-semibold text-slate-900">
                  Operator · ostatnia tura
                </h3>
                <AnswerTurnTimings
                  timings={resolvedTimings}
                  degraded={resolvedDegraded}
                />
                {traceId ? (
                  <TraceIdLine
                    traceId={traceId}
                    wrapCode
                    className="mt-2 text-xs text-slate-500"
                  />
                ) : null}
                <details className="mt-3 text-xs text-slate-600">
                  <summary className="min-h-11 cursor-pointer select-none font-medium text-slate-700">
                    Debug tury
                  </summary>
                  <pre className="mt-2 max-h-64 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-2 font-mono text-[11px] leading-snug text-slate-800">
                    {JSON.stringify(
                      buildChatTurnDebugJson({
                        fragments,
                        answer,
                        answerStreamText,
                        answerTimingsMs,
                        answerDegraded,
                        traceId,
                        answerRewrittenQuery,
                        answerQueryClass,
                      }),
                      null,
                      2,
                    )}
                  </pre>
                </details>
              </div>
            </PersistentDetails>
          ) : null}
          {!answerBusy &&
          traceId &&
          fragments.length > 0 &&
          goldenDraftQuery.trim() ? (
            <SearchEvaluationPanel
              storageKey={DETAILS_STORAGE_KEYS.answerFeedback}
              traceId={traceId}
              query={goldenDraftQuery}
              queryClass={answerQueryClass}
              fragments={fragments}
              vote={null}
              source="answer"
              referenceAnswerHint={streamingText ?? ""}
              showVotes={false}
            />
          ) : null}
        </div>
      </div>
    </section>
  );
}

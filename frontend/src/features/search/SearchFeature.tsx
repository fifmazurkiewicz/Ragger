import { useId } from "react";
import { SearchFunnel } from "../../components/search/SearchFunnel";
import { SearchStageTrace } from "../../components/search/SearchStageTrace";
import type {
  DrexRejectedItem,
  Fragment,
  SearchTrace,
  StageEvent,
} from "../../api/types";
import { DEGRADED_LABELS } from "./searchLabels";
import { ResultsList } from "./ResultsList";
import { SearchFeedback } from "./SearchFeedback";
import type { SearchFeedbackVote } from "./searchFeedbackStorage";
import { TraceIdLine } from "../../components/langfuse/TraceIdLine";
import { GoldenPlaygroundDraftPanel } from "../golden/GoldenPlaygroundDraftPanel";
import type { AuthSession } from "../auth/useAuthSession";
import { RetrievalAclContext } from "../auth/RetrievalAclContext";

export function SearchFeature({
  query,
  onQueryChange,
  onSearch,
  searchBusy,
  searchError,
  searchMockBanner,
  searchTitleSuffix,
  activeDocFilename,
  activeDocCompleted,
  searchScopeDocOnly,
  onSearchScopeDocOnlyChange,
  diagnosticMode,
  onDiagnosticModeChange,
  searchResultsAnnounced,
  searchStages,
  searchTimingsMs,
  searchDegraded,
  searchDrexRejected,
  searchTrace,
  searchFunnelExpanded,
  onToggleFunnelExpanded,
  traceId,
  searchQueryClass,
  searchAbstain,
  searchAbstainMessage,
  fragments,
  searchFeedbackVote,
  onSearchFeedback,
  auth,
}: {
  auth: Pick<AuthSession, "status" | "user">;
  query: string;
  onQueryChange: (value: string) => void;
  onSearch: () => void;
  searchBusy: boolean;
  searchError: string | null;
  searchMockBanner: boolean;
  searchTitleSuffix: string;
  activeDocFilename: string | null;
  activeDocCompleted: boolean;
  searchScopeDocOnly: boolean;
  onSearchScopeDocOnlyChange: (checked: boolean) => void;
  diagnosticMode: boolean;
  onDiagnosticModeChange: (enabled: boolean) => void;
  searchResultsAnnounced: string;
  searchStages: StageEvent[];
  searchTimingsMs: Record<string, number>;
  searchDegraded: string[];
  searchDrexRejected: DrexRejectedItem[];
  searchTrace: SearchTrace | null;
  searchFunnelExpanded: boolean;
  onToggleFunnelExpanded: () => void;
  traceId: string | null;
  searchQueryClass: string;
  searchAbstain: boolean;
  searchAbstainMessage: string | null;
  fragments: Fragment[];
  searchFeedbackVote: SearchFeedbackVote | null;
  onSearchFeedback: (vote: SearchFeedbackVote) => void;
}) {
  const searchInputId = useId();

  return (
    <section
      aria-labelledby="search-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="search-heading" className="text-lg font-medium">
        Wyszukiwanie
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        <code className="text-xs">POST /v1/search</code> ({searchTitleSuffix}
        {searchMockBanner ? ", mock włączony" : ""})
      </p>
      <RetrievalAclContext auth={auth} />
      <div className="mt-4 flex flex-col gap-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex flex-1 flex-col gap-1">
            <label
              htmlFor={searchInputId}
              className="text-sm font-medium text-slate-800"
            >
              Pytanie
            </label>
            <input
              id={searchInputId}
              type="search"
              value={query}
              onChange={(e) => onQueryChange(e.target.value)}
              placeholder="Zadaj pytanie o treść dokumentów"
              className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm focus:border-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
            />
          </div>
          <button
            type="button"
            disabled={searchBusy}
            onClick={() => onSearch()}
            className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
          >
            {searchBusy ? "Szukam…" : "Szukaj"}
          </button>
        </div>
        {activeDocFilename && activeDocCompleted ? (
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={searchScopeDocOnly}
              onChange={(e) => onSearchScopeDocOnlyChange(e.target.checked)}
              className="size-4 rounded border-slate-300"
            />
            Szukaj tylko w:{" "}
            <span className="font-medium">{activeDocFilename}</span>
          </label>
        ) : (
          <p className="text-xs text-slate-500" role="status">
            Zakres: wszystkie gotowe dokumenty w indeksie.
          </p>
        )}
        <label className="flex items-center gap-2 text-sm text-slate-700">
          <input
            type="checkbox"
            checked={diagnosticMode}
            onChange={(e) => onDiagnosticModeChange(e.target.checked)}
            className="size-4 rounded border-slate-300"
          />
          Tryb diagnostyczny (pełny lejek, ślad kandydatów, odrzuceni na Drex)
        </label>
      </div>
      {searchBusy ? (
        <p className="mt-3 text-sm text-slate-600" role="status">
          Odbieranie strumienia wyszukiwania…
        </p>
      ) : null}
      <p className="sr-only" aria-live="polite">
        {searchResultsAnnounced}
      </p>
      {searchError ? (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {searchError}
        </p>
      ) : null}
      <SearchFunnel
        stageEvents={searchStages}
        timingsMs={searchTimingsMs}
        degraded={searchDegraded}
        degradedLabels={DEGRADED_LABELS}
        drexRejected={searchDrexRejected}
        diagnosticMode={diagnosticMode}
        expanded={searchFunnelExpanded}
        onToggleExpanded={onToggleFunnelExpanded}
      />
      {diagnosticMode && searchTrace ? (
        <SearchStageTrace trace={searchTrace} />
      ) : null}
      {traceId ? (
        <>
          <TraceIdLine traceId={traceId} />
          {!searchBusy && !searchError ? (
            <>
              <SearchFeedback
                traceId={traceId}
                vote={searchFeedbackVote}
                disabled={searchBusy}
                onVote={onSearchFeedback}
              />
              {fragments.length > 0 ? (
                <GoldenPlaygroundDraftPanel
                  traceId={traceId}
                  query={query}
                  queryClass={searchQueryClass}
                  fragments={fragments}
                  source="search"
                  feedbackVote={searchFeedbackVote}
                  disabled={searchBusy}
                />
              ) : null}
            </>
          ) : null}
        </>
      ) : null}
      {searchAbstain && fragments.length === 0 ? (
        <p className="mt-3 text-sm text-slate-600" role="status">
          {searchAbstainMessage ?? "Brak trafień (abstain)."}
        </p>
      ) : null}
      {typeof searchTimingsMs.drex === "number" ||
      typeof searchTimingsMs.total === "number" ? (
        <p className="mt-3 font-mono text-xs text-slate-600" role="status">
          {[
            typeof searchTimingsMs.drex === "number"
              ? `Drex ${Math.round(searchTimingsMs.drex)}ms`
              : null,
            typeof searchTimingsMs.total === "number"
              ? `total ${
                  searchTimingsMs.total >= 1000
                    ? `${(searchTimingsMs.total / 1000).toFixed(
                        searchTimingsMs.total >= 10000 ? 1 : 2,
                      )}s`
                    : `${Math.round(searchTimingsMs.total)}ms`
                }`
              : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      ) : null}
      <ResultsList fragments={fragments} />
    </section>
  );
}

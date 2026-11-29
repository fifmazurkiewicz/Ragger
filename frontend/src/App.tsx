import { useCallback, useEffect, useId, useRef, useState } from "react";
import {
  fetchHealth,
  getDocumentChunks,
  HttpError,
  searchDocuments,
  uploadDocuments,
  watchJobEvents,
} from "./api/client";
import type {
  DocumentChunk,
  DrexRejectedItem,
  Fragment,
  IngestJobStatus,
  QueuedUploadItem,
  StageEvent,
} from "./api/types";
import { SearchFunnel } from "./components/search/SearchFunnel";
import {
  DREX_P_YES_THRESHOLD,
  formatStageChips,
} from "./components/search/stageChips";

type BackendHealth = "loading" | "ok" | "down";

type UploadRow =
  | {
      filename: string;
      kind: "rejected";
      detail: string;
    }
  | {
      filename: string;
      kind: "job";
      doc_id: string;
      job_id: string;
      job: IngestJobStatus | null;
      streamError?: string | null;
      connectingHint?: string | null;
    };

const TERMINAL_JOB = new Set(["completed", "failed"]);
const MOCK_SEARCH_ENABLED = import.meta.env.VITE_MOCK_API === "1";
const DIAGNOSTIC_PREF_KEY = "ragger.diagnosticMode";

function readDiagnosticPref(): boolean {
  try {
    return localStorage.getItem(DIAGNOSTIC_PREF_KEY) === "1";
  } catch {
    return false;
  }
}

const DEGRADED_LABELS: Record<string, string> = {
  router_timeout: "Router: limit czasu",
  embedding_unavailable: "Embeddingi niedostępne (brak kNN)",
  drex_skipped: "DREx pominięty",
  rerank_skipped: "Rerank pominięty",
};

function ingestProgress(status: IngestJobStatus["status"]): number {
  switch (status) {
    case "queued":
      return 10;
    case "parsing":
      return 30;
    case "chunking":
      return 55;
    case "indexing":
      return 80;
    case "completed":
      return 100;
    case "failed":
      return 100;
    default:
      return 0;
  }
}

function ingestStepLabel(status: IngestJobStatus["status"]): string {
  switch (status) {
    case "queued":
      return "Kolejka";
    case "parsing":
      return "Docling";
    case "chunking":
      return "Chunkowanie";
    case "indexing":
      return "Indeksowanie";
    case "completed":
      return "Gotowe";
    case "failed":
      return "Błąd";
    default:
      return status;
  }
}

function ingestErrorLabel(
  code: NonNullable<IngestJobStatus["error_code"]>,
): string {
  switch (code) {
    case "index_unavailable":
      return "Indeks niedostępny (503) — ingest przerwany.";
    case "embedding_unavailable":
      return "Embeddingi niedostępne — ingest przerwany.";
    case "invalid_pdf":
      return "Nieprawidłowy plik PDF.";
    case "parse_failed":
      return "Parsowanie dokumentu nie powiodło się.";
    case "interrupted":
      return "Ingest przerwany.";
    default:
      return `error_code: ${code}`;
  }
}

function PlainText({
  text,
  className = "mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-800",
}: {
  text: string;
  className?: string;
}) {
  return <p className={className}>{text}</p>;
}

export default function App() {
  const uploadInputId = useId();
  const searchInputId = useId();
  const uploadInputRef = useRef<HTMLInputElement>(null);
  const searchAbortRef = useRef<AbortController | null>(null);
  const jobUnsubRef = useRef<Map<string, () => void>>(new Map());
  const chunksAbortRef = useRef<AbortController | null>(null);
  const chunksRequestRef = useRef(0);
  const pendingAutoLoadDocIdRef = useRef<string | null>(null);

  const [backendHealth, setBackendHealth] = useState<BackendHealth>("loading");
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadRows, setUploadRows] = useState<UploadRow[]>([]);
  const [activeDocId, setActiveDocId] = useState<string | null>(null);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [chunksNextOffset, setChunksNextOffset] = useState<number | null>(null);
  const [chunksLoading, setChunksLoading] = useState(false);
  const [chunksError, setChunksError] = useState<string | null>(null);
  const [chunksPendingIngest, setChunksPendingIngest] = useState(false);
  const [query, setQuery] = useState(
    "ile kosztuje wypłata z bankomatu za granicą",
  );
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [fragments, setFragments] = useState<Fragment[]>([]);
  const [searchStages, setSearchStages] = useState<StageEvent[]>([]);
  const [traceId, setTraceId] = useState<string | null>(null);
  const [searchAbstain, setSearchAbstain] = useState(false);
  const [searchAbstainMessage, setSearchAbstainMessage] = useState<
    string | null
  >(null);
  const [searchDegraded, setSearchDegraded] = useState<string[]>([]);
  const [searchTimingsMs, setSearchTimingsMs] = useState<Record<string, number>>(
    {},
  );
  const [searchDrexRejected, setSearchDrexRejected] = useState<
    DrexRejectedItem[]
  >([]);
  const [searchFunnelExpanded, setSearchFunnelExpanded] = useState(false);
  const [diagnosticMode, setDiagnosticMode] = useState(readDiagnosticPref);
  const [searchMockBanner, setSearchMockBanner] = useState(MOCK_SEARCH_ENABLED);
  const [searchScopeDocOnly, setSearchScopeDocOnly] = useState(false);
  const [searchResultsAnnounced, setSearchResultsAnnounced] = useState("");

  const activeDocRow = uploadRows.find(
    (r): r is Extract<UploadRow, { kind: "job" }> =>
      r.kind === "job" && r.doc_id === activeDocId,
  );
  const activeDocCompleted = activeDocRow?.job?.status === "completed";
  const activeDocFailed = activeDocRow?.job?.status === "failed";
  const activeDocFilename = activeDocRow?.filename ?? null;

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    let active = true;
    async function checkHealth() {
      try {
        const data = await fetchHealth(controller.signal);
        if (active) setBackendHealth(data.status === "ok" ? "ok" : "down");
      } catch (error) {
        if (active) {
          if (error instanceof DOMException && error.name === "AbortError") {
            setBackendHealth("down");
          } else {
            setBackendHealth("down");
          }
        }
      } finally {
        clearTimeout(timeout);
      }
    }
    void checkHealth();
    return () => {
      active = false;
      clearTimeout(timeout);
      controller.abort();
    };
  }, []);

  const loadChunks = useCallback(
    async (docId: string, offset = 0, append = false) => {
      chunksAbortRef.current?.abort();
      const controller = new AbortController();
      chunksAbortRef.current = controller;
      const requestId = ++chunksRequestRef.current;

      setChunksLoading(true);
      setChunksError(null);
      setChunksPendingIngest(false);
      try {
        const data = await getDocumentChunks(
          docId,
          offset,
          100,
          controller.signal,
        );
        if (requestId !== chunksRequestRef.current) return;
        setChunks((prev) => (append ? [...prev, ...data.items] : data.items));
        setChunksNextOffset(data.next_offset);
      } catch (error) {
        if (requestId !== chunksRequestRef.current) return;
        if (error instanceof DOMException && error.name === "AbortError")
          return;
        const is409 = error instanceof HttpError && error.status === 409;
        const message = is409
          ? "Dokument w trakcie przetwarzania — chunki będą dostępne po zakończeniu ingestu."
          : error instanceof Error
            ? error.message
            : "Nie udało się pobrać chunków.";
        setChunksError(message);
        setChunksPendingIngest(is409);
        if (!append) setChunks([]);
        setChunksNextOffset(null);
      } finally {
        if (requestId === chunksRequestRef.current) {
          setChunksLoading(false);
        }
      }
    },
    [],
  );

  const selectDocument = useCallback(
    (docId: string) => {
      setActiveDocId(docId);
      const row = uploadRows.find(
        (r): r is Extract<UploadRow, { kind: "job" }> =>
          r.kind === "job" && r.doc_id === docId,
      );
      const completed = row?.job?.status === "completed";
      setChunks([]);
      setChunksNextOffset(null);
      setChunksError(null);
      setChunksPendingIngest(false);
      if (completed) {
        void loadChunks(docId, 0, false);
      }
    },
    [loadChunks, uploadRows],
  );

  const attachJobWatch = useCallback((item: QueuedUploadItem) => {
    if (jobUnsubRef.current.has(item.job_id)) return;

    const clearSub = () => {
      jobUnsubRef.current.get(item.job_id)?.();
      jobUnsubRef.current.delete(item.job_id);
    };

    const stop = watchJobEvents(
      item.job_id,
      (status) => {
        setUploadRows((rows) =>
          rows.map((row) =>
            row.kind === "job" && row.job_id === item.job_id
              ? {
                  ...row,
                  job: status,
                  streamError: null,
                  connectingHint: null,
                }
              : row,
          ),
        );
        if (status.status === "completed") {
          setActiveDocId((current) => {
            if (current === null) {
              pendingAutoLoadDocIdRef.current = status.doc_id;
              return status.doc_id;
            }
            return current;
          });
        }
        if (TERMINAL_JOB.has(status.status)) {
          clearSub();
        }
      },
      (message) => {
        setUploadRows((rows) =>
          rows.map((row) =>
            row.kind === "job" && row.job_id === item.job_id
              ? { ...row, streamError: message, connectingHint: null }
              : row,
          ),
        );
        clearSub();
      },
      () => {
        setUploadRows((rows) =>
          rows.map((row) =>
            row.kind === "job" && row.job_id === item.job_id
              ? { ...row, connectingHint: "Łączenie ponowne…" }
              : row,
          ),
        );
      },
    );
    jobUnsubRef.current.set(item.job_id, stop);
  }, []);

  useEffect(() => {
    const docId = pendingAutoLoadDocIdRef.current;
    if (!docId) return;
    pendingAutoLoadDocIdRef.current = null;
    void loadChunks(docId, 0, false);
  }, [activeDocId, loadChunks]);

  useEffect(() => {
    const unsubs = jobUnsubRef;
    const searchAbort = searchAbortRef;
    return () => {
      for (const stop of unsubs.current.values()) stop();
      unsubs.current.clear();
      searchAbort.current?.abort();
      chunksAbortRef.current?.abort();
    };
  }, []);

  const onUpload = useCallback(
    async (fileList: FileList | null) => {
      if (!fileList?.length) return;
      for (const stop of jobUnsubRef.current.values()) stop();
      jobUnsubRef.current.clear();

      setUploadBusy(true);
      setUploadError(null);
      setFragments([]);
      setSearchStages([]);
      setTraceId(null);
      setSearchAbstain(false);
      setSearchAbstainMessage(null);
      setSearchDegraded([]);
      try {
        const response = await uploadDocuments(Array.from(fileList));
        const rows: UploadRow[] = [];
        for (const item of response.items) {
          if (item.status === "rejected") {
            rows.push({
              filename: item.filename,
              kind: "rejected",
              detail: item.error.detail ?? item.error.error,
            });
            continue;
          }
          rows.push({
            filename: item.filename,
            kind: "job",
            doc_id: item.doc_id,
            job_id: item.job_id,
            job: null,
          });
          attachJobWatch(item);
        }
        setUploadRows(rows);
      } catch (error) {
        setUploadError(
          error instanceof Error ? error.message : "Upload nie powiódł się.",
        );
      } finally {
        setUploadBusy(false);
        if (uploadInputRef.current) uploadInputRef.current.value = "";
      }
    },
    [attachJobWatch],
  );

  const onSearch = useCallback(async () => {
    const trimmed = query.trim();
    if (!trimmed) return;
    searchAbortRef.current?.abort();
    const controller = new AbortController();
    searchAbortRef.current = controller;
    setSearchBusy(true);
    setSearchError(null);
    setSearchStages([]);
    setFragments([]);
    setSearchAbstain(false);
    setSearchAbstainMessage(null);
    setSearchDegraded([]);
    setSearchResultsAnnounced("");
    try {
      const scopeDocId =
        searchScopeDocOnly &&
        activeDocId &&
        activeDocCompleted &&
        !activeDocFailed
          ? activeDocId
          : undefined;
      const data = await searchDocuments(
        {
          query: trimmed,
          scope: scopeDocId ? { doc_ids: [scopeDocId] } : undefined,
        },
        controller.signal,
      );
      setFragments(data.results);
      setSearchStages(data.stage_events);
      setTraceId(data.trace_id);
      setSearchAbstain(data.abstain);
      setSearchAbstainMessage(data.message ?? null);
      setSearchDegraded(data.degraded ?? []);
      setSearchTimingsMs(data.timings_ms ?? {});
      setSearchDrexRejected(data.drex_rejected ?? []);
      setSearchFunnelExpanded(diagnosticMode);
      if (data.mock) setSearchMockBanner(true);
      const count = data.results.length;
      setSearchResultsAnnounced(
        data.abstain && count === 0
          ? data.message
            ? `Abstain: ${data.message}`
            : "Brak trafień (abstain)."
          : `Znaleziono ${count} wyników.`,
      );
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") return;
      setSearchError(
        error instanceof Error
          ? error.message
          : "Wyszukiwanie nie powiodło się.",
      );
    } finally {
      setSearchBusy(false);
    }
  }, [
    activeDocCompleted,
    activeDocFailed,
    activeDocId,
    query,
    diagnosticMode,
    searchScopeDocOnly,
  ]);

  const onDiagnosticModeChange = useCallback((enabled: boolean) => {
    setDiagnosticMode(enabled);
    setSearchFunnelExpanded(enabled);
    try {
      if (enabled) localStorage.setItem(DIAGNOSTIC_PREF_KEY, "1");
      else localStorage.removeItem(DIAGNOSTIC_PREF_KEY);
    } catch {
      /* preferencje opcjonalne */
    }
  }, []);

  const healthText =
    backendHealth === "loading"
      ? "Sprawdzanie backendu…"
      : backendHealth === "ok"
        ? "Backend dostępny · tryb lokalny (bez uwierzytelniania)"
        : "Backend niedostępny — ingest wymaga działającego API na :8000";

  const allRejected =
    uploadRows.length > 0 && uploadRows.every((r) => r.kind === "rejected");

  const searchTitleSuffix = searchMockBanner
    ? "wyszukiwanie (mock / SSE)"
    : "wyszukiwanie (SSE)";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {searchMockBanner ? (
        <div
          role="status"
          className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-center text-sm text-amber-900"
        >
          Dane przykładowe (mock) — wyniki wyszukiwania nie pochodzą z backendu.
        </div>
      ) : null}
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-baseline justify-between gap-3 px-4 py-5 sm:px-6">
          <div>
            <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">
              Ragger · UI-13 · R1
            </p>
            <h1 className="text-2xl font-semibold tracking-tight">
              Ingest na API · {searchTitleSuffix}
            </h1>
          </div>
          <p
            role="status"
            aria-live="polite"
            className="text-sm text-slate-600"
          >
            {healthText}
          </p>
        </div>
      </header>

      <main className="mx-auto grid max-w-5xl gap-6 px-4 py-8 sm:px-6 lg:grid-cols-2">
        <section
          aria-labelledby="upload-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 id="upload-heading" className="text-lg font-medium">
            Upload PDF
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            <code className="text-xs">POST /v1/documents</code> — wiele plików,
            status przez{" "}
            <code className="text-xs">GET /v1/jobs/&#123;id&#125;/events</code>{" "}
            (SSE).
          </p>
          <div className="mt-4">
            <input
              ref={uploadInputRef}
              id={uploadInputId}
              type="file"
              accept="application/pdf,.pdf"
              multiple
              className="peer sr-only"
              disabled={uploadBusy}
              onChange={(e) => void onUpload(e.target.files)}
            />
            <label
              htmlFor={uploadInputId}
              className="inline-flex min-h-11 cursor-pointer items-center rounded-lg border border-slate-300 bg-slate-50 px-4 py-2 text-sm font-medium hover:bg-slate-100 peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-slate-600"
            >
              Wybierz pliki PDF
            </label>
          </div>
          {uploadBusy ? (
            <p className="mt-3 text-sm text-slate-600" role="status">
              Wysyłanie…
            </p>
          ) : null}
          {uploadError ? (
            <p role="alert" className="mt-3 text-sm text-red-700">
              {uploadError}
            </p>
          ) : null}
          {!uploadBusy && uploadRows.length === 0 && !uploadError ? (
            <p className="mt-4 text-sm text-slate-500">
              Brak wgranych plików — wybierz jeden lub więcej PDF.
            </p>
          ) : null}
          {uploadRows.length > 0 ? (
            <ul className="mt-4 space-y-3" aria-label="Status plików">
              {uploadRows.map((row, index) => (
                <li
                  key={
                    row.kind === "job"
                      ? row.job_id
                      : `rejected-${index}-${row.filename}`
                  }
                >
                  {row.kind === "rejected" ? (
                    <p className="text-sm text-amber-800" role="status">
                      <span className="font-medium">{row.filename}</span> ·
                      odrzucono: {row.detail}
                    </p>
                  ) : (
                    <IngestStatusPanel
                      filename={row.filename}
                      status={row.job}
                      streamError={row.streamError}
                      connectingHint={row.connectingHint}
                      onSelect={() => selectDocument(row.doc_id)}
                      selected={activeDocId === row.doc_id}
                    />
                  )}
                </li>
              ))}
            </ul>
          ) : null}
          {allRejected ? (
            <p className="mt-3 text-sm text-slate-500" role="status">
              Wszystkie pliki odrzucone — popraw format i spróbuj ponownie.
            </p>
          ) : null}
        </section>

        <section
          aria-labelledby="search-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 id="search-heading" className="text-lg font-medium">
            Wyszukiwanie
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            <code className="text-xs">POST /v1/search</code> (SSE
            {searchMockBanner ? ", mock włączony" : ""})
          </p>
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
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Zadaj pytanie o treść dokumentów"
                  className="min-h-11 rounded-lg border border-slate-300 px-3 text-sm focus:border-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-500"
                />
              </div>
              <button
                type="button"
                disabled={searchBusy}
                onClick={() => void onSearch()}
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
                  onChange={(e) => setSearchScopeDocOnly(e.target.checked)}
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
              Tryb diagnostyczny (pełny lejek, odrzuceni na Drex)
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
            onToggleExpanded={() => setSearchFunnelExpanded((v) => !v)}
          />
          {traceId ? (
            <p className="mt-2 font-mono text-xs text-slate-500">
              trace_id: {traceId}
            </p>
          ) : null}
          {searchAbstain && fragments.length === 0 ? (
            <p className="mt-3 text-sm text-slate-600" role="status">
              {searchAbstainMessage ?? "Brak trafień (abstain)."}
            </p>
          ) : null}
          <ResultsList fragments={fragments} />
        </section>

        <section
          aria-labelledby="chunks-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2"
        >
          <h2 id="chunks-heading" className="text-lg font-medium">
            Chunki dokumentu
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            <code className="text-xs">
              GET /v1/documents/&#123;doc_id&#125;/chunks
            </code>{" "}
            — strona, sekcja, typ, path
          </p>
          {activeDocId ? (
            <p className="mt-2 font-mono text-xs text-slate-500">
              doc_id: {activeDocId}
            </p>
          ) : null}
          {activeDocId && activeDocRow?.job && !activeDocCompleted ? (
            <p className="mt-4 text-sm text-slate-600" role="status">
              Przetwarzanie dokumentu ({activeDocRow.job.status}) — chunki po
              zakończeniu ingestu.
            </p>
          ) : null}
          {chunksLoading && chunks.length === 0 ? (
            <p className="mt-4 text-sm text-slate-600" role="status">
              Ładowanie chunków…
            </p>
          ) : null}
          {chunksError ? (
            <p
              role={chunksPendingIngest ? "status" : "alert"}
              className={`mt-4 text-sm ${
                chunksPendingIngest ? "text-slate-600" : "text-red-700"
              }`}
            >
              {chunksError}
            </p>
          ) : null}
          {!activeDocId && !chunksLoading ? (
            <p className="mt-4 text-sm text-slate-500">
              Wgraj PDF, aby zobaczyć listę chunków po zakończeniu ingestu.
            </p>
          ) : null}
          {activeDocId &&
          activeDocCompleted &&
          !chunksLoading &&
          !chunksError &&
          chunks.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500" role="status">
              Brak chunków w tym dokumencie.
            </p>
          ) : null}
          {chunks.length > 0 ? (
            <>
              <ul className="mt-4 divide-y divide-slate-100">
                {chunks.map((chunk) => (
                  <li key={chunk.chunk_id} className="py-3">
                    <div className="flex flex-wrap gap-2 text-xs text-slate-500">
                      <span className="font-mono">{chunk.chunk_id}</span>
                      <span>s. {chunk.page}</span>
                      {chunk.section ? <span>{chunk.section}</span> : null}
                      <span>{chunk.kind}</span>
                      <span className="text-slate-600">{chunk.path}</span>
                    </div>
                    <PlainText text={chunk.text} />
                  </li>
                ))}
              </ul>
              {chunksNextOffset != null ? (
                <button
                  type="button"
                  disabled={chunksLoading}
                  className="mt-4 min-h-11 rounded-lg border border-slate-300 px-4 text-sm hover:bg-slate-50 disabled:opacity-50"
                  onClick={() =>
                    activeDocId &&
                    void loadChunks(activeDocId, chunksNextOffset, true)
                  }
                >
                  {chunksLoading ? "Ładowanie…" : "Załaduj więcej"}
                </button>
              ) : null}
            </>
          ) : null}
        </section>
      </main>
    </div>
  );
}

function IngestStatusPanel({
  filename,
  status,
  selected,
  streamError,
  connectingHint,
  onSelect,
}: {
  filename: string;
  status: IngestJobStatus | null;
  selected: boolean;
  streamError?: string | null;
  connectingHint?: string | null;
  onSelect: () => void;
}) {
  const progress = status ? ingestProgress(status.status) : 0;
  const failed = status?.status === "failed";
  const completed = status?.status === "completed";

  return (
    <div
      className={`rounded-lg border p-3 ${
        selected ? "border-slate-400 bg-slate-50" : "border-slate-100"
      }`}
    >
      <div aria-live="polite" className="space-y-2">
        <p className="text-sm font-medium text-slate-800">{filename}</p>
        {status ? (
          <>
            <p className="text-xs text-slate-500 font-mono">{status.job_id}</p>
            <div
              className="h-2 overflow-hidden rounded-full bg-slate-100"
              role="progressbar"
              aria-label={`Postęp: ${filename}`}
              aria-valuenow={progress}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div
                className={`h-full rounded-full motion-reduce:transition-none transition-[width] duration-300 ${
                  failed ? "bg-red-600" : "bg-emerald-600"
                }`}
                style={{ width: `${progress}%` }}
              />
            </div>
            <p className="text-xs text-slate-500" role="status">
              {status.status} · {ingestStepLabel(status.status)}
              {status.status !== "failed"
                ? ` · ${status.chunks_count} chunków`
                : null}
            </p>
            {failed && status.error_code ? (
              <p role="alert" className="text-xs text-red-700">
                {ingestErrorLabel(status.error_code)}
              </p>
            ) : null}
          </>
        ) : (
          <p className="text-xs text-slate-500" role="status">
            {connectingHint ?? "Łączenie SSE…"}
          </p>
        )}
        {streamError ? (
          <p role="alert" className="text-xs text-red-700">
            {streamError}
          </p>
        ) : null}
      </div>
      {completed ? (
        <button
          type="button"
          onClick={onSelect}
          className="mt-3 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-left text-sm font-medium hover:bg-slate-50"
        >
          Pokaż chunki
        </button>
      ) : null}
    </div>
  );
}

function ResultsList({ fragments }: { fragments: Fragment[] }) {
  if (!fragments.length) {
    return (
      <p className="mt-4 text-sm text-slate-500">
        Uruchom wyszukiwanie, aby zobaczyć fragmenty z pozycjami BM25 / kNN /
        RRF.
      </p>
    );
  }
  return (
    <ol className="mt-4 space-y-4">
      {fragments.map((item) => (
        <li
          key={`${item.chunk_id}-${item.rank}`}
          className="rounded-lg border border-slate-100 bg-slate-50 p-3"
        >
          <div className="flex flex-wrap items-baseline gap-2">
            <span className="text-sm font-semibold">#{item.rank}</span>
            <span className="text-sm text-slate-700">{item.source.label}</span>
            <span className="text-xs text-slate-500">
              score {item.score.toFixed(3)}
            </span>
          </div>
          <PlainText
            text={item.text}
            className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-800"
          />
          {item.stages ? (
            <ul
              className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600"
              aria-label={`Etapy rankingu dla wyniku #${item.rank}`}
            >
              {formatStageChips(item.stages).map((chip) => (
                <li key={chip} className="font-mono">
                  {chip}
                </li>
              ))}
              {item.stages.drex?.p_yes != null &&
              item.stages.drex.p_yes < DREX_P_YES_THRESHOLD ? (
                <li className="text-amber-800">
                  odpadł na Drex: P(tak) {item.stages.drex.p_yes.toFixed(2)} &lt;{" "}
                  {DREX_P_YES_THRESHOLD}
                </li>
              ) : null}
            </ul>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

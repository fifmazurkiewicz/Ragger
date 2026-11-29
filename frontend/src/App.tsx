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
  Fragment,
  IngestJobStatus,
  QueuedUploadItem,
  StageEvent,
} from "./api/types";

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
    };

const TERMINAL_JOB = new Set(["completed", "failed"]);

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

function stageLabel(
  name: string,
  pos?: { rank: number | null; score: number | null },
) {
  if (!pos || pos.rank == null) return `${name}: —`;
  const score =
    pos.score != null ? ` (${pos.score.toFixed(pos.score < 1 ? 3 : 1)})` : "";
  return `${name}: #${pos.rank}${score}`;
}

function PlainText({
  text,
  className = "mt-1 text-sm leading-relaxed text-slate-800",
}: {
  text: string;
  className?: string;
}) {
  const ref = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.textContent = text;
  }, [text]);
  return <p ref={ref} className={className} />;
}

export default function App() {
  const uploadInputId = useId();
  const searchInputId = useId();
  const searchAbortRef = useRef<AbortController | null>(null);
  const jobUnsubRef = useRef<Map<string, () => void>>(new Map());

  const [backendHealth, setBackendHealth] = useState<BackendHealth>("loading");
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadRows, setUploadRows] = useState<UploadRow[]>([]);
  const [activeDocId, setActiveDocId] = useState<string | null>(null);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [chunksNextOffset, setChunksNextOffset] = useState<number | null>(null);
  const [chunksLoading, setChunksLoading] = useState(false);
  const [chunksError, setChunksError] = useState<string | null>(null);
  const [query, setQuery] = useState(
    "ile kosztuje wypłata z bankomatu za granicą",
  );
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [fragments, setFragments] = useState<Fragment[]>([]);
  const [searchStages, setSearchStages] = useState<StageEvent[]>([]);
  const [traceId, setTraceId] = useState<string | null>(null);
  const [searchAbstain, setSearchAbstain] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    let active = true;
    async function checkHealth() {
      try {
        const data = await fetchHealth();
        if (active) setBackendHealth(data.status === "ok" ? "ok" : "down");
      } catch {
        if (active) setBackendHealth("down");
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
      setChunksLoading(true);
      setChunksError(null);
      try {
        const data = await getDocumentChunks(docId, offset);
        setChunks((prev) => (append ? [...prev, ...data.items] : data.items));
        setChunksNextOffset(data.next_offset);
      } catch (error) {
        const message =
          error instanceof HttpError && error.status === 409
            ? "Dokument nie jest jeszcze gotowy (ingest w toku)."
            : error instanceof Error
              ? error.message
              : "Nie udało się pobrać chunków.";
        setChunksError(message);
        if (!append) setChunks([]);
        setChunksNextOffset(null);
      } finally {
        setChunksLoading(false);
      }
    },
    [],
  );

  const selectDocument = useCallback(
    (docId: string) => {
      setActiveDocId(docId);
      setChunks([]);
      setChunksNextOffset(null);
      setChunksError(null);
      void loadChunks(docId, 0, false);
    },
    [loadChunks],
  );

  const attachJobWatch = useCallback(
    (item: QueuedUploadItem) => {
      if (jobUnsubRef.current.has(item.job_id)) return;
      const stop = watchJobEvents(
        item.job_id,
        (status) => {
          setUploadRows((rows) =>
            rows.map((row) =>
              row.kind === "job" && row.job_id === item.job_id
                ? { ...row, job: status }
                : row,
            ),
          );
          if (status.status === "completed") {
            selectDocument(status.doc_id);
          }
          if (TERMINAL_JOB.has(status.status)) {
            jobUnsubRef.current.get(item.job_id)?.();
            jobUnsubRef.current.delete(item.job_id);
          }
        },
        (message) => setUploadError(message),
      );
      jobUnsubRef.current.set(item.job_id, stop);
    },
    [selectDocument],
  );

  useEffect(() => {
    const unsubs = jobUnsubRef;
    const searchAbort = searchAbortRef;
    return () => {
      for (const stop of unsubs.current.values()) stop();
      unsubs.current.clear();
      searchAbort.current?.abort();
    };
  }, []);

  const onUpload = useCallback(
    async (fileList: FileList | null) => {
      if (!fileList?.length) return;
      setUploadBusy(true);
      setUploadError(null);
      setFragments([]);
      setSearchStages([]);
      setTraceId(null);
      setSearchAbstain(false);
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
        const firstQueued = response.items.find((i) => i.status === "queued");
        if (firstQueued && firstQueued.status === "queued") {
          selectDocument(firstQueued.doc_id);
        }
      } catch (error) {
        setUploadError(
          error instanceof Error ? error.message : "Upload nie powiódł się.",
        );
      } finally {
        setUploadBusy(false);
      }
    },
    [attachJobWatch, selectDocument],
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
    try {
      const data = await searchDocuments(
        {
          query: trimmed,
          scope: activeDocId ? { doc_ids: [activeDocId] } : undefined,
        },
        controller.signal,
      );
      setFragments(data.results);
      setSearchStages(data.stage_events);
      setTraceId(data.trace_id);
      setSearchAbstain(data.abstain);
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
  }, [activeDocId, query]);

  const healthText =
    backendHealth === "loading"
      ? "Sprawdzanie backendu…"
      : backendHealth === "ok"
        ? "Backend dostępny · tryb lokalny (bez uwierzytelniania)"
        : "Backend niedostępny — ingest wymaga działającego API na :8000";

  const allRejected =
    uploadRows.length > 0 && uploadRows.every((r) => r.kind === "rejected");

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-baseline justify-between gap-3 px-4 py-5 sm:px-6">
          <div>
            <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">
              Ragger · UI-12 · R0
            </p>
            <h1 className="text-2xl font-semibold tracking-tight">
              Ingest na API · wyszukiwanie (mock / SSE)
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
            <label
              htmlFor={uploadInputId}
              className="inline-flex min-h-11 cursor-pointer items-center rounded-lg border border-slate-300 bg-slate-50 px-4 py-2 text-sm font-medium hover:bg-slate-100"
            >
              Wybierz pliki PDF
            </label>
            <input
              id={uploadInputId}
              type="file"
              accept="application/pdf,.pdf"
              multiple
              className="sr-only"
              disabled={uploadBusy}
              onChange={(e) => void onUpload(e.target.files)}
            />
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
              {uploadRows.map((row) => (
                <li key={row.kind === "job" ? row.job_id : row.filename}>
                  {row.kind === "rejected" ? (
                    <p className="text-sm text-amber-800" role="status">
                      <span className="font-medium">{row.filename}</span> ·
                      odrzucono: {row.detail}
                    </p>
                  ) : (
                    <IngestStatusPanel
                      filename={row.filename}
                      status={row.job}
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
            Pytanie
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            <code className="text-xs">POST /v1/search</code> (SSE, mock gdy{" "}
            <code className="text-xs">VITE_MOCK_API</code> ≠ 0)
          </p>
          <div className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input
              id={searchInputId}
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="min-h-11 flex-1 rounded-lg border border-slate-300 px-3 text-sm focus:border-slate-500 focus:outline-none focus:ring-2 focus:ring-slate-200"
            />
            <button
              type="button"
              disabled={searchBusy}
              onClick={() => void onSearch()}
              className="min-h-11 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-50"
            >
              {searchBusy ? "Szukam…" : "Szukaj"}
            </button>
          </div>
          {searchBusy ? (
            <p className="mt-3 text-sm text-slate-600" role="status">
              Odbieranie strumienia wyszukiwania…
            </p>
          ) : null}
          {searchError ? (
            <p role="alert" className="mt-3 text-sm text-red-700">
              {searchError}
            </p>
          ) : null}
          {searchStages.length > 0 ? (
            <ul className="mt-3 space-y-1 font-mono text-xs text-slate-600">
              {searchStages.map((s) => (
                <li key={`${s.stage}-${s.elapsed_ms}`}>
                  {s.stage}: {s.candidates} kandydatów · {s.elapsed_ms} ms
                </li>
              ))}
            </ul>
          ) : null}
          {traceId ? (
            <p className="mt-2 font-mono text-xs text-slate-500">
              trace_id: {traceId}
            </p>
          ) : null}
          {searchAbstain && fragments.length === 0 ? (
            <p className="mt-3 text-sm text-slate-600" role="status">
              Brak trafień (abstain).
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
          {chunksLoading && chunks.length === 0 ? (
            <p className="mt-4 text-sm text-slate-600" role="status">
              Ładowanie chunków…
            </p>
          ) : null}
          {chunksError ? (
            <p role="alert" className="mt-4 text-sm text-red-700">
              {chunksError}
            </p>
          ) : null}
          {!activeDocId && !chunksLoading ? (
            <p className="mt-4 text-sm text-slate-500">
              Wgraj PDF, aby zobaczyć listę chunków po zakończeniu ingestu.
            </p>
          ) : null}
          {activeDocId &&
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
                      <span className="text-slate-400">{chunk.path}</span>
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
  onSelect,
}: {
  filename: string;
  status: IngestJobStatus | null;
  selected: boolean;
  onSelect: () => void;
}) {
  const progress = status ? ingestProgress(status.status) : 0;
  const failed = status?.status === "failed";

  return (
    <div
      className={`rounded-lg border p-3 ${
        selected ? "border-slate-400 bg-slate-50" : "border-slate-100"
      }`}
    >
      <button
        type="button"
        onClick={onSelect}
        className="w-full text-left"
        disabled={!status || status.status !== "completed"}
      >
        <p className="text-sm font-medium text-slate-800">{filename}</p>
        {status ? (
          <>
            <p className="mt-1 text-xs text-slate-500 font-mono">
              {status.job_id}
            </p>
            <div className="mt-3">
              <div
                className="h-2 overflow-hidden rounded-full bg-slate-100"
                role="progressbar"
                aria-valuenow={progress}
                aria-valuemin={0}
                aria-valuemax={100}
              >
                <div
                  className={`h-full rounded-full transition-[width] duration-300 ${
                    failed ? "bg-red-600" : "bg-emerald-600"
                  }`}
                  style={{ width: `${progress}%` }}
                />
              </div>
              <p className="mt-2 text-xs text-slate-500">
                {status.status} · {ingestStepLabel(status.status)}
                {status.status !== "failed"
                  ? ` · ${status.chunks_count} chunków`
                  : null}
              </p>
              {failed && status.error_code ? (
                <p role="alert" className="mt-1 text-xs text-red-700">
                  error_code: {status.error_code}
                </p>
              ) : null}
            </div>
          </>
        ) : (
          <p className="mt-2 text-xs text-slate-500" role="status">
            Łączenie SSE…
          </p>
        )}
      </button>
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
            className="mt-2 text-sm leading-relaxed text-slate-800"
          />
          {item.stages ? (
            <p className="mt-2 font-mono text-xs text-slate-600">
              {stageLabel("BM25", item.stages.bm25)} ·{" "}
              {stageLabel("kNN", item.stages.knn)} ·{" "}
              {stageLabel("RRF", item.stages.rrf)}
            </p>
          ) : null}
        </li>
      ))}
    </ol>
  );
}

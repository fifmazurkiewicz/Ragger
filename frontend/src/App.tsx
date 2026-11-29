import { useCallback, useEffect, useId, useState } from "react";
import {
  fetchHealth,
  getDocumentChunks,
  getIngestJob,
  searchDocuments,
  uploadDocuments,
} from "./api/client";
import type { DocumentChunk, Fragment, IngestJobStatus } from "./api/types";

type BackendHealth = "loading" | "ok" | "down";

function stageLabel(
  name: string,
  pos?: { rank: number | null; score: number | null },
) {
  if (!pos || pos.rank == null) return `${name}: —`;
  const score =
    pos.score != null ? ` (${pos.score.toFixed(pos.score < 1 ? 3 : 1)})` : "";
  return `${name}: #${pos.rank}${score}`;
}

export default function App() {
  const uploadInputId = useId();
  const searchInputId = useId();
  const [backendHealth, setBackendHealth] = useState<BackendHealth>("loading");
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [job, setJob] = useState<IngestJobStatus | null>(null);
  const [chunks, setChunks] = useState<DocumentChunk[]>([]);
  const [activeDocId, setActiveDocId] = useState<string | null>(null);
  const [query, setQuery] = useState(
    "ile kosztuje wypłata z bankomatu za granicą",
  );
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [fragments, setFragments] = useState<Fragment[]>([]);
  const [traceId, setTraceId] = useState<string | null>(null);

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

  useEffect(() => {
    if (!job?.job_id || job.status === "completed" || job.status === "failed") {
      return;
    }
    const timer = setInterval(() => {
      void getIngestJob(job.job_id)
        .then((next) => {
          setJob(next);
          if (next.status === "completed" && next.doc_id) {
            setActiveDocId(next.doc_id);
          }
        })
        .catch(() => setUploadError("Nie udało się odpytać statusu ingestu."));
    }, 800);
    return () => clearInterval(timer);
  }, [job?.job_id, job?.status]);

  useEffect(() => {
    if (!activeDocId) return;
    void getDocumentChunks(activeDocId)
      .then((data) => setChunks(data.chunks))
      .catch(() => setUploadError("Nie udało się pobrać chunków."));
  }, [activeDocId]);

  const onUpload = useCallback(async (fileList: FileList | null) => {
    if (!fileList?.length) return;
    setUploadBusy(true);
    setUploadError(null);
    setFragments([]);
    setTraceId(null);
    setChunks([]);
    try {
      const response = await uploadDocuments(Array.from(fileList));
      const item = response.items[0];
      if (!item?.job_id) {
        throw new Error("Brak job_id w odpowiedzi uploadu.");
      }
      setActiveDocId(item.doc_id);
      const status = await getIngestJob(item.job_id);
      setJob(status);
    } catch (error) {
      setUploadError(
        error instanceof Error ? error.message : "Upload nie powiódł się.",
      );
    } finally {
      setUploadBusy(false);
    }
  }, []);

  const onSearch = useCallback(async () => {
    const trimmed = query.trim();
    if (!trimmed) return;
    setSearchBusy(true);
    setSearchError(null);
    try {
      const data = await searchDocuments({
        query: trimmed,
        scope: activeDocId ? { doc_ids: [activeDocId] } : undefined,
      });
      setFragments(data.results);
      setTraceId(data.trace_id);
    } catch (error) {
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
        ? "Backend (/health) dostępny"
        : "Backend (/health) niedostępny — mock API /v1 w dev";

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-baseline justify-between gap-3 px-4 py-5 sm:px-6">
          <div>
            <p className="text-xs font-medium tracking-wide text-slate-500 uppercase">
              Ragger · UI-12 · R0
            </p>
            <h1 className="text-2xl font-semibold tracking-tight">
              Walking skeleton (mock OpenAPI)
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
            <code className="text-xs">POST /v1/documents</code> — w dev mock
            Vite, docelowo SH-13 / ING-01.
          </p>
          <div className="mt-4">
            <label
              htmlFor={uploadInputId}
              className="inline-flex min-h-11 cursor-pointer items-center rounded-lg border border-slate-300 bg-slate-50 px-4 py-2 text-sm font-medium hover:bg-slate-100"
            >
              Wybierz plik PDF
            </label>
            <input
              id={uploadInputId}
              type="file"
              accept="application/pdf,.pdf"
              className="sr-only"
              disabled={uploadBusy}
              onChange={(e) => void onUpload(e.target.files)}
            />
          </div>
          {uploadError ? (
            <p role="alert" className="mt-3 text-sm text-red-700">
              {uploadError}
            </p>
          ) : null}
          {job ? <IngestStatusPanel status={job} className="mt-5" /> : null}
        </section>

        <section
          aria-labelledby="search-heading"
          className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h2 id="search-heading" className="text-lg font-medium">
            Pytanie
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            <code className="text-xs">POST /v1/search</code> z{" "}
            <code className="text-xs">include_stages</code>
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
          {searchError ? (
            <p role="alert" className="mt-3 text-sm text-red-700">
              {searchError}
            </p>
          ) : null}
          {traceId ? (
            <p className="mt-2 font-mono text-xs text-slate-500">
              trace_id: {traceId}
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
            </code>
          </p>
          {activeDocId ? (
            <p className="mt-2 font-mono text-xs text-slate-500">
              doc_id: {activeDocId}
            </p>
          ) : null}
          {chunks.length === 0 ? (
            <p className="mt-4 text-sm text-slate-500">
              Wgraj PDF, aby zobaczyć listę chunków po zakończeniu ingestu.
            </p>
          ) : (
            <ul className="mt-4 divide-y divide-slate-100">
              {chunks.map((chunk) => (
                <li key={chunk.chunk_id} className="py-3">
                  <div className="flex flex-wrap gap-2 text-xs text-slate-500">
                    <span className="font-mono">{chunk.chunk_id}</span>
                    <span>s. {chunk.page}</span>
                    {chunk.section ? <span>{chunk.section}</span> : null}
                    <span>{chunk.tokens} tokenów</span>
                  </div>
                  <p className="mt-1 text-sm leading-relaxed text-slate-800">
                    {chunk.text}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  );
}

function IngestStatusPanel({
  status,
  className,
}: {
  status: IngestJobStatus;
  className?: string;
}) {
  return (
    <div className={className}>
      <p className="text-sm font-medium text-slate-800">Status ingestu</p>
      <p className="mt-1 text-sm text-slate-600">
        {status.filename} · <span className="font-mono">{status.job_id}</span>
      </p>
      <div className="mt-3">
        <div
          className="h-2 overflow-hidden rounded-full bg-slate-100"
          role="progressbar"
          aria-valuenow={status.progress}
          aria-valuemin={0}
          aria-valuemax={100}
        >
          <div
            className="h-full rounded-full bg-emerald-600 transition-[width] duration-300"
            style={{ width: `${status.progress}%` }}
          />
        </div>
        <p className="mt-2 text-xs text-slate-500">
          {status.status} · {status.progress}% · {status.step ?? "—"}
        </p>
      </div>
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
          <p className="mt-2 text-sm leading-relaxed">{item.text}</p>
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

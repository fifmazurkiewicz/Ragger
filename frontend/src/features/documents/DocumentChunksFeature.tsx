import { PlainText } from "../../components/PlainText";
import type { DocumentChunk, IngestJobStatus } from "../../api/types";
import { ingestProgress, ingestStepLabel } from "../ingest/ingestLabels";
import { IngestProgressSteps } from "../ingest/IngestProgressSteps";

export function DocumentChunksFeature({
  activeDocId,
  activeDocCompleted,
  activeJobStatus,
  ingestConnectingHint,
  ingestStreamError,
  chunks,
  chunksLoading,
  chunksError,
  chunksPendingIngest,
  chunksNextOffset,
  onLoadMore,
}: {
  activeDocId: string | null;
  activeDocCompleted: boolean;
  activeJobStatus: IngestJobStatus | null | undefined;
  ingestConnectingHint?: string | null;
  ingestStreamError?: string | null;
  chunks: DocumentChunk[];
  chunksLoading: boolean;
  chunksError: string | null;
  chunksPendingIngest: boolean;
  chunksNextOffset: number | null;
  onLoadMore: () => void;
}) {
  return (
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
      {activeDocId && !activeDocCompleted ? (
        <div
          className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-3"
          role="status"
          aria-live="polite"
        >
          <p className="text-sm font-medium text-slate-800">
            Ingest w toku (SSE)
          </p>
          {activeJobStatus ? (
            <>
              <IngestProgressSteps status={activeJobStatus.status} />
              <div
                className="mt-2 h-2 overflow-hidden rounded-full bg-slate-200"
                role="progressbar"
                aria-valuenow={ingestProgress(activeJobStatus.status)}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label="Postęp ingestu"
              >
                <div
                  className="h-full rounded-full bg-emerald-600 transition-[width] duration-300 motion-reduce:transition-none"
                  style={{
                    width: `${ingestProgress(activeJobStatus.status)}%`,
                  }}
                />
              </div>
              <p className="mt-2 text-xs text-slate-600">
                {ingestStepLabel(activeJobStatus.status)} ·{" "}
                {activeJobStatus.chunks_count} chunków
              </p>
            </>
          ) : (
            <p className="mt-2 text-xs text-slate-600">
              {ingestConnectingHint ?? "Oczekiwanie na status SSE…"}
            </p>
          )}
          {ingestStreamError ? (
            <p className="mt-2 text-xs text-red-700" role="alert">
              {ingestStreamError}
            </p>
          ) : null}
        </div>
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
              onClick={onLoadMore}
            >
              {chunksLoading ? "Ładowanie…" : "Załaduj więcej"}
            </button>
          ) : null}
        </>
      ) : null}
    </section>
  );
}

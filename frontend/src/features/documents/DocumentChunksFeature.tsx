import { useState } from "react";
import { PlainText } from "../../components/PlainText";
import type { DocumentChunk, IngestJobStatus } from "../../api/types";
import { ingestProgress, ingestStepLabel } from "../ingest/ingestLabels";
import { IngestProgressSteps } from "../ingest/IngestProgressSteps";
import { estimateTokenCount } from "./chunkStats";

function previewExcerpt(text: string, max = 120): string {
  const oneLine = text.replace(/\s+/g, " ").trim();
  if (oneLine.length <= max) return oneLine;
  return `${oneLine.slice(0, max)}…`;
}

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
  chunksInTrash,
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
  chunksInTrash: boolean;
  chunksNextOffset: number | null;
  onLoadMore: () => void;
}) {
  const [selectedChunkId, setSelectedChunkId] = useState<string | null>(null);

  const selectedChunk =
    selectedChunkId != null
      ? (chunks.find((c) => c.chunk_id === selectedChunkId) ?? null)
      : null;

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
        — strona, sekcja, typ; szacowane tokeny (~÷4 znaki). Wybierz wiersz, aby
        zobaczyć pełny tekst.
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
          role={chunksPendingIngest || chunksInTrash ? "status" : "alert"}
          className={`mt-4 text-sm ${
            chunksInTrash
              ? "text-amber-900"
              : chunksPendingIngest
                ? "text-slate-600"
                : "text-red-700"
          }`}
        >
          {chunksError}
        </p>
      ) : null}
      {!activeDocId && !chunksLoading ? (
        <p className="mt-4 text-sm text-slate-500">
          Wgraj PDF lub DOCX, aby zobaczyć listę chunków po zakończeniu ingestu.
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
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <ul
            className="divide-y divide-slate-100 rounded-lg border border-slate-100"
            aria-label="Lista chunków"
          >
            {chunks.map((chunk) => {
              const selected = selectedChunk?.chunk_id === chunk.chunk_id;
              const tokens = estimateTokenCount(chunk.text);
              return (
                <li key={chunk.chunk_id}>
                  <button
                    type="button"
                    className={`w-full px-3 py-3 text-left transition-colors hover:bg-slate-50 ${
                      selected
                        ? "bg-emerald-50 ring-1 ring-inset ring-emerald-200"
                        : ""
                    }`}
                    aria-pressed={selected}
                    onClick={() => setSelectedChunkId(chunk.chunk_id)}
                  >
                    <div className="flex flex-wrap gap-2 text-xs text-slate-500">
                      <span className="font-mono">{chunk.chunk_id}</span>
                      {chunk.page != null ? <span>s. {chunk.page}</span> : null}
                      {chunk.section ? <span>{chunk.section}</span> : null}
                      <span>{chunk.kind}</span>
                      <span title="Szacowane tokeny">~{tokens} tok.</span>
                      <span className="text-slate-600">{chunk.path}</span>
                    </div>
                    <p className="mt-1 line-clamp-2 text-sm text-slate-800">
                      {previewExcerpt(chunk.text)}
                    </p>
                  </button>
                </li>
              );
            })}
          </ul>
          <div
            className="rounded-lg border border-slate-100 bg-slate-50 p-3"
            aria-live="polite"
          >
            <h3 className="text-sm font-medium text-slate-900">
              Podgląd chunka
            </h3>
            {selectedChunk ? (
              <>
                <p className="mt-1 font-mono text-xs text-slate-500">
                  {selectedChunk.chunk_id} · ~{" "}
                  {estimateTokenCount(selectedChunk.text)} tokenów (szac.)
                </p>
                <div className="mt-3 max-h-96 overflow-y-auto rounded border border-slate-200 bg-white p-3">
                  <PlainText text={selectedChunk.text} />
                </div>
              </>
            ) : (
              <p className="mt-2 text-sm text-slate-600">
                Wybierz chunk z listy po lewej.
              </p>
            )}
          </div>
        </div>
      ) : null}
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
    </section>
  );
}

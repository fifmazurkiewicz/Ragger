import { useEffect, useId, useRef } from "react";
import { IngestStatusPanel } from "./IngestStatusPanel";
import type { UploadRow } from "./types";

export function IngestFeature({
  uploadBusy,
  uploadError,
  uploadRows,
  activeDocId,
  onUpload,
  onSelectDocument,
}: {
  uploadBusy: boolean;
  uploadError: string | null;
  uploadRows: UploadRow[];
  activeDocId: string | null;
  onUpload: (files: FileList | null) => void;
  onSelectDocument: (docId: string) => void;
}) {
  const uploadInputId = useId();
  const uploadInputRef = useRef<HTMLInputElement>(null);
  const allRejected =
    uploadRows.length > 0 && uploadRows.every((r) => r.kind === "rejected");

  useEffect(() => {
    if (!uploadBusy && uploadInputRef.current) {
      uploadInputRef.current.value = "";
    }
  }, [uploadBusy]);

  return (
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
          onChange={(e) => onUpload(e.target.files)}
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
                  onSelect={() => onSelectDocument(row.doc_id)}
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
  );
}

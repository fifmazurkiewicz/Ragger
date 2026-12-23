import { IngestStatusPanel } from "./IngestStatusPanel";
import { PdfUploadDropzone } from "./PdfUploadDropzone";
import { UploadTargetPicker } from "./UploadTargetPicker";
import type { UploadGroupOption, UploadTarget } from "./uploadTarget";
import { uploadBlockedReason } from "./uploadTarget";
import type { UploadRow } from "./types";

export function IngestFeature({
  uploadBusy,
  uploadError,
  uploadRows,
  uploadBatchId,
  uploadIdempotencyReplayed,
  activeDocId,
  onUpload,
  onSelectDocument,
  onCancelJob,
  cancelBusyJobId,
  uploadTarget,
  onUploadTargetChange,
  uploadGroupOptions,
  uploadGroupsLoading,
}: {
  uploadBusy: boolean;
  uploadError: string | null;
  uploadRows: UploadRow[];
  uploadBatchId: string | null;
  uploadIdempotencyReplayed: boolean;
  activeDocId: string | null;
  onUpload: (files: FileList | null) => void;
  onSelectDocument: (docId: string) => void;
  onCancelJob: (jobId: string) => void;
  cancelBusyJobId: string | null;
  uploadTarget: UploadTarget;
  onUploadTargetChange: (target: UploadTarget) => void;
  uploadGroupOptions: UploadGroupOption[];
  uploadGroupsLoading: boolean;
}) {
  const blockedReason = uploadBlockedReason(uploadTarget);
  const allRejected =
    uploadRows.length > 0 && uploadRows.every((r) => r.kind === "rejected");

  return (
    <section
      aria-labelledby="upload-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="upload-heading" className="text-lg font-medium">
        Wgraj PDF lub DOCX
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        Przeciągnij jeden lub więcej plików PDF lub DOCX albo wybierz z dysku.
        Wybierz, czy dokument ma trafić do Twojego prywatnego katalogu, czy do
        grupy. Postęp indeksowania zobaczysz poniżej dla każdego pliku.
      </p>
      <UploadTargetPicker
        value={uploadTarget}
        onChange={onUploadTargetChange}
        groups={uploadGroupOptions}
        groupsLoading={uploadGroupsLoading}
        disabled={uploadBusy}
      />
      {blockedReason ? (
        <p className="mt-3 text-sm text-red-700" role="alert">
          {blockedReason}
        </p>
      ) : null}
      <PdfUploadDropzone
        disabled={uploadBusy || blockedReason !== null}
        onFiles={(files) => onUpload(files)}
      />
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
          Brak wgranych plików — wybierz jeden lub więcej PDF/DOCX.
        </p>
      ) : null}
      {uploadBatchId ? (
        <p className="mt-3 text-xs text-slate-600" role="status">
          Paczka wysłana{" "}
          <span className="font-mono text-slate-800">{uploadBatchId}</span>
          {uploadIdempotencyReplayed ? (
            <>
              {" "}
              ·{" "}
              <span className="text-amber-800">
                Powtórzone wysłanie — bez nowego indeksowania (ten sam wynik co
                wcześniej)
              </span>
            </>
          ) : null}
        </p>
      ) : null}
      {uploadRows.length > 0 ? (
        <ul className="mt-4 space-y-3" aria-label="Status plików">
          {uploadRows.map((row, index) => (
            <li
              key={
                row.kind === "job"
                  ? row.job_id
                  : `${row.kind}-${index}-${row.filename}`
              }
            >
              {row.kind === "rejected" ? (
                <p className="text-sm text-amber-800" role="status">
                  <span className="font-medium">{row.filename}</span> ·
                  odrzucono: {row.detail}
                </p>
              ) : row.kind === "unchanged" ? (
                <p className="text-sm text-slate-700" role="status">
                  <span className="font-medium">{row.filename}</span> · bez
                  zmian — ten plik jest już zaindeksowany.{" "}
                  <button
                    type="button"
                    className="min-h-11 rounded px-1 font-medium text-slate-900 underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
                    onClick={() => onSelectDocument(row.doc_id)}
                  >
                    Pokaż dokument
                  </button>
                </p>
              ) : (
                <IngestStatusPanel
                  filename={row.filename}
                  status={row.job}
                  streamError={row.streamError}
                  connectingHint={row.connectingHint}
                  onSelect={() => onSelectDocument(row.doc_id)}
                  selected={activeDocId === row.doc_id}
                  onCancel={() => onCancelJob(row.job_id)}
                  cancelBusy={cancelBusyJobId === row.job_id}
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

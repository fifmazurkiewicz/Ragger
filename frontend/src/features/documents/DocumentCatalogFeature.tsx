import { useRef, useState } from "react";
import type { DocumentSummary } from "../../api/types";
import {
  catalogIngestLabel,
  formatCatalogChunkCount,
  formatCatalogDate,
  catalogRowKey,
} from "./catalogLabels";
import { CatalogListTargetPicker } from "./CatalogListTargetPicker";
import { documentPlacementLabel } from "./documentPlacementLabel";
import type { CatalogListTarget } from "./catalogListTarget";

export type CatalogView = "active" | "trash";

export function DocumentCatalogFeature({
  view,
  onViewChange,
  listTarget,
  onListTargetChange,
  items,
  loading,
  error,
  activeDocId,
  busyDocId,
  onRefresh,
  onSelect,
  onTrash,
  onRestore,
  onPurge,
  onReplace,
  catalogChunkCounts,
  catalogGroupNames,
}: {
  view: CatalogView;
  onViewChange: (view: CatalogView) => void;
  listTarget: CatalogListTarget;
  onListTargetChange: (target: CatalogListTarget) => void;
  items: DocumentSummary[];
  loading: boolean;
  error: string | null;
  activeDocId: string | null;
  busyDocId: string | null;
  catalogChunkCounts: Record<string, number | null | undefined>;
  catalogGroupNames?: Record<string, string>;
  onRefresh: () => void;
  onSelect: (docId: string) => void;
  onTrash: (docId: string, title: string) => void;
  onRestore: (docId: string) => void;
  onPurge: (docId: string, title: string) => void;
  onReplace: (docId: string, file: File) => void;
}) {
  const tabActive = view === "active";
  const tabTrash = view === "trash";
  const replaceInputRef = useRef<HTMLInputElement>(null);
  const [replaceDocId, setReplaceDocId] = useState<string | null>(null);

  const openReplacePicker = (docId: string) => {
    setReplaceDocId(docId);
    replaceInputRef.current?.click();
  };

  return (
    <section
      aria-labelledby="catalog-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="catalog-heading" className="text-lg font-medium">
            Katalog dokumentów
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Dokumenty prywatne i grupowe, do których masz dostęp.
            {tabTrash ? (
              <> Po 30 dniach w koszu dokument jest usuwany automatycznie.</>
            ) : null}
          </p>
        </div>
        <button
          type="button"
          className="min-h-11 rounded-lg border border-slate-300 bg-slate-50 px-4 py-2 text-sm font-medium hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
          disabled={loading}
          onClick={onRefresh}
        >
          Odśwież
        </button>
      </div>

      <input
        ref={replaceInputRef}
        data-testid="catalog-replace-file"
        type="file"
        accept="application/pdf,.pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,.docx"
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        onChange={(event) => {
          const file = event.target.files?.[0];
          event.target.value = "";
          if (file && replaceDocId) onReplace(replaceDocId, file);
          setReplaceDocId(null);
        }}
      />

      <CatalogListTargetPicker
        value={listTarget}
        onChange={onListTargetChange}
        disabled={loading}
      />

      <div
        role="tablist"
        aria-label="Widok katalogu"
        className="mt-4 flex gap-2"
      >
        <button
          type="button"
          role="tab"
          aria-selected={tabActive}
          className={`min-h-11 rounded-lg px-4 py-2 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600 ${
            tabActive
              ? "bg-slate-900 text-white"
              : "bg-slate-100 text-slate-700 hover:bg-slate-200"
          }`}
          onClick={() => onViewChange("active")}
        >
          Aktywne
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tabTrash}
          className={`min-h-11 rounded-lg px-4 py-2 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600 ${
            tabTrash
              ? "bg-slate-900 text-white"
              : "bg-slate-100 text-slate-700 hover:bg-slate-200"
          }`}
          onClick={() => onViewChange("trash")}
        >
          Kosz
        </button>
      </div>

      {loading ? (
        <p className="mt-4 text-sm text-slate-600" role="status">
          Ładowanie katalogu…
        </p>
      ) : null}
      {error ? (
        <p className="mt-4 text-sm text-red-700" role="alert">
          {error}
        </p>
      ) : null}

      {!loading && !error && items.length === 0 ? (
        <p className="mt-4 text-sm text-slate-500" role="status">
          {tabTrash
            ? "Kosz jest pusty."
            : "Brak dokumentów — wgraj PDF lub DOCX powyżej."}
        </p>
      ) : null}

      {items.length > 0 ? (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-slate-600">
              <tr>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Tytuł
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Miejsce
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Wersja
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Status ingestu
                </th>
                {!tabTrash ? (
                  <th scope="col" className="py-2 pr-4 font-medium">
                    Chunki
                  </th>
                ) : null}
                <th scope="col" className="py-2 pr-4 font-medium">
                  {tabTrash ? "Usunięto" : "Utworzono"}
                </th>
                <th scope="col" className="py-2 font-medium">
                  Akcje
                </th>
              </tr>
            </thead>
            <tbody>
              {items.map((row) => {
                const doc = row.document;
                const selected = activeDocId === doc.doc_id;
                const busy = busyDocId === doc.doc_id;
                return (
                  <tr
                    key={catalogRowKey(row)}
                    className={`border-b border-slate-100 ${
                      selected ? "bg-slate-50" : ""
                    }`}
                  >
                    <td className="py-3 pr-4">
                      <p className="font-medium text-slate-900">{doc.title}</p>
                      <p className="text-xs text-slate-500">{doc.filename}</p>
                    </td>
                    <td className="py-3 pr-4 text-slate-700">
                      {documentPlacementLabel(doc, catalogGroupNames)}
                    </td>
                    <td className="py-3 pr-4 tabular-nums text-slate-700">
                      {row.version ?? "—"}
                    </td>
                    <td className="py-3 pr-4">
                      {catalogIngestLabel(row.ingest_status)}
                    </td>
                    {!tabTrash ? (
                      <td className="py-3 pr-4 text-slate-600 tabular-nums">
                        {row.ingest_status === "completed"
                          ? formatCatalogChunkCount(
                              catalogChunkCounts[doc.doc_id],
                            )
                          : "—"}
                      </td>
                    ) : null}
                    <td className="py-3 pr-4 text-slate-600">
                      {tabTrash && doc.deleted_at
                        ? formatCatalogDate(doc.deleted_at)
                        : formatCatalogDate(doc.created_at)}
                    </td>
                    <td className="py-3">
                      <div className="flex flex-wrap gap-2">
                        {!tabTrash ? (
                          <>
                            <button
                              type="button"
                              className="min-h-11 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
                              disabled={busy}
                              onClick={() => onSelect(doc.doc_id)}
                            >
                              {selected ? "Wybrany" : "Chunki"}
                            </button>
                            <button
                              type="button"
                              className="min-h-11 rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-1.5 text-sm font-medium text-emerald-900 hover:bg-emerald-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-emerald-700"
                              disabled={busy}
                              onClick={() => openReplacePicker(doc.doc_id)}
                            >
                              Zastąp nową wersją
                            </button>
                            <button
                              type="button"
                              className="min-h-11 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-sm font-medium text-red-800 hover:bg-red-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-600"
                              disabled={busy}
                              onClick={() => onTrash(doc.doc_id, doc.title)}
                            >
                              Do kosza
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              className="min-h-11 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-600"
                              disabled={busy}
                              onClick={() => onRestore(doc.doc_id)}
                            >
                              Przywróć
                            </button>
                            <button
                              type="button"
                              className="min-h-11 rounded-lg border border-red-300 bg-red-50 px-3 py-1.5 text-sm font-medium text-red-900 hover:bg-red-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-red-600"
                              disabled={busy}
                              onClick={() => onPurge(doc.doc_id, doc.title)}
                            >
                              Usuń na stałe
                            </button>
                          </>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}

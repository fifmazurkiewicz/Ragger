import type { DocumentChunkAggregate } from "./documentChunkAggregates";
import { CHUNK_PROFILE_CARDS, type ChunkProfileId } from "./chunkingProfiles";

export function DocumentChunkingFeature({
  activeDocId,
  activeDocCompleted,
  stats,
  statsLoading,
  ingestChunkCount,
  activeProfile,
  onProfileChange,
}: {
  activeDocId: string | null;
  activeDocCompleted: boolean;
  stats: DocumentChunkAggregate | null;
  statsLoading: boolean;
  ingestChunkCount: number | null;
  activeProfile: ChunkProfileId;
  onProfileChange: (id: ChunkProfileId) => void;
}) {
  return (
    <section
      aria-labelledby="chunking-heading"
      className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
    >
      <h2 id="chunking-heading" className="text-lg font-medium">
        Chunkowanie dokumentu (UI-10)
      </h2>
      <p className="mt-1 text-sm text-slate-600">
        Porównanie strategii i statystyki z załadowanych chunków. Aktywny profil
        to preferencja lokalna do czasu ING-07 (API profili).
      </p>
      {!activeDocId ? (
        <p className="mt-4 text-sm text-slate-500" role="status">
          Wybierz dokument, aby zobaczyć statystyki chunkowania.
        </p>
      ) : null}
      {activeDocId && !activeDocCompleted ? (
        <p className="mt-4 text-sm text-slate-600" role="status">
          Ingest w toku — statystyki pojawią się po zakończeniu.
        </p>
      ) : null}
      <div
        className="mt-4 grid gap-3 md:grid-cols-3"
        role="list"
        aria-label="Profile chunkowania"
      >
        {CHUNK_PROFILE_CARDS.map((card) => {
          const selected = card.id === activeProfile;
          const disabled = !card.available;
          return (
            <article
              key={card.id}
              role="listitem"
              className={`rounded-lg border p-3 ${
                selected
                  ? "border-emerald-400 bg-emerald-50"
                  : "border-slate-200 bg-slate-50"
              }`}
            >
              <h3 className="text-sm font-medium text-slate-900">
                {card.title}
              </h3>
              <p className="mt-1 text-xs text-slate-600">{card.description}</p>
              <p className="mt-2 text-xs text-slate-500">
                {card.available ? "Dostępny w ingest" : "Planowany (ING-07)"}
              </p>
              <button
                type="button"
                disabled={disabled}
                aria-pressed={selected}
                className="mt-3 min-h-11 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm font-medium hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50"
                onClick={() => onProfileChange(card.id)}
              >
                {selected ? "Profil główny (lokalnie)" : "Ustaw jako główny"}
              </button>
            </article>
          );
        })}
      </div>
      {activeDocId && activeDocCompleted ? (
        <div className="mt-4 rounded-lg border border-slate-100 bg-slate-50 p-4">
          <h3 className="text-sm font-medium text-slate-900">
            Statystyki (załadowane chunki)
          </h3>
          {statsLoading ? (
            <p className="mt-2 text-sm text-slate-600" role="status">
              Ładowanie…
            </p>
          ) : stats && stats.total > 0 ? (
            <dl className="mt-2 grid gap-2 text-sm text-slate-700 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <dt className="text-xs text-slate-500">Chunki łącznie</dt>
                <dd className="font-mono">{stats.total}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Tekst / tabele</dt>
                <dd className="font-mono">
                  {stats.textCount} / {stats.tableCount}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Strony (unikalne)</dt>
                <dd className="font-mono">{stats.pageSpan}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Sekcje</dt>
                <dd className="font-mono">{stats.sectionCount}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Tokeny ~ (suma)</dt>
                <dd className="font-mono">{stats.totalTokensEst}</dd>
              </div>
              <div>
                <dt className="text-xs text-slate-500">Śr. / max tokenów</dt>
                <dd className="font-mono">
                  {stats.avgTokensEst} / {stats.maxTokensEst}
                </dd>
              </div>
              {ingestChunkCount != null ? (
                <div className="sm:col-span-2 lg:col-span-3">
                  <dt className="text-xs text-slate-500">
                    Chunki w śladzie ingestu (krok chunking)
                  </dt>
                  <dd className="font-mono">{ingestChunkCount}</dd>
                </div>
              ) : null}
            </dl>
          ) : (
            <p className="mt-2 text-sm text-slate-500" role="status">
              Brak chunków w buforze UI — załaduj listę poniżej.
            </p>
          )}
          <p className="mt-3 text-xs text-slate-500">
            Wyniki benchmarku profili: zakładka Jakość (QA-08 / smoke w repo).
            Porównanie obok siebie wymaga ING-07.
          </p>
        </div>
      ) : null}
    </section>
  );
}

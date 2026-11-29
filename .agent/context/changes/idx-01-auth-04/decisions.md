# Decyzje
Zakres i kontrakty zatwierdzone w zleceniu; wykonanie natywne w tym worktree.
Jeden adapter AsyncQdrantClient, konfiguracja czytana z kontraktu JSON.
Nie migrować niezgodnych kolekcji: jawny błąd; uzupełnić brakujące indeksy.
Wektory dostarcza async callable: mapping chunk_id -> ChunkVectors, aby zachować
Protocol index_chunks(chunks). Walidacja całej paczki przed pierwszym zapisem.
wait=true i kontrola payloadu/wektorów odczytem po zapisie; błąd -> IndexingError.
Odczyt tylko przez query(principal, vector, scope), bez dowolnego filtra klienta.
Brak principala -> PermissionError przed siecią. Scope doc_ids/group_ids/owner_id
zawsze AND; owner_id scope służy również do jawnego testu podszycia.
Startup próbuje provisioning; awaria zostawia /health działające (liveness),
app.state.index_ready=False, bez umożliwienia odczytów przez adapter.
Brak retry/broadening i brak telemetrii zgodnie z lokalnym kontraktem R0.

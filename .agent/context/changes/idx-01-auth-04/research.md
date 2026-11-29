# Fakty
- contracts/qdrant.json: dense 1024 Cosine, sparse IDF, pięć indeksów payload.
- contracts/index.py: async index_chunks(Sequence[Chunk]), duplicate IDs rejected,
  sukces dopiero po widoczności, częściowy zapis może przetrwać błąd.
- docs/r0-contracts.md: owner OR group, scope AND ACL, principal serwerowy.
- docs/testing-strategy.md D-116: obowiązkowy prawdziwy Qdrant, wpływ wysoki.
- qdrant-client 1.16.2 i serwer 1.16.3: ten sam minor; pin dokładny.
  https://github.com/qdrant/qdrant-client/releases/tag/v1.16.2
  https://qdrant.tech/documentation/search/filtering/
  https://qdrant.tech/documentation/manage-data/indexing/
  Weryfikacja 2026-11-29.
- Graft check: Permission denied; fallback focused rg, bez instalowania narzędzi.
- Docker daemon początkowo niedostępny; uruchomiono OrbStack za zgodą narzędzia.

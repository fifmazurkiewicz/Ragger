# Fakty

- QdrantIndex już implementuje ChunkIndexer i przyjmuje vector_provider.
- Kontrakt wymaga 1024 dense i sparse bez IDF; upsert czeka na widoczność.
- Brak aktualnego klienta embeddingów i tokenizera. httpx dotąd tylko dev.
- OpenRouter POST /api/v1/embeddings: input string[], data indeksowane index,
  usage.prompt_tokens/total_tokens; cost jest opcjonalny.
  https://openrouter.ai/docs/api/api-reference/embeddings/create-embeddings (2026-11-29).
- spaCy PL model pl_core_news_sm 3.8.0 zgodny z spaCy 3.8:
  https://github.com/explosion/spacy-models/blob/master/compatibility.json.
- Graft check: Permission denied w lokalnym runtime; użyto focused rg.

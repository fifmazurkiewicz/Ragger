"""OpenRouter BGE-M3 boundary. No automatic retries of paid requests."""

import math
from collections import OrderedDict
from collections.abc import Sequence

import httpx

from ragger.contracts.index import IndexingError

MODEL = "baai/bge-m3"
ENDPOINT = "https://openrouter.ai/api/v1/embeddings"


class OpenRouterEmbeddings:
    def __init__(
        self,
        client: httpx.AsyncClient,
        api_key: str,
        *,
        batch_size: int = 32,
        cache_size: int = 256,
        timeout: float = 30,
    ) -> None:
        if (
            batch_size < 1
            or cache_size < 0
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("invalid embedding configuration")
        self._client = client
        self._api_key = api_key
        self.batch_size = batch_size
        self.cache_size = cache_size
        self.timeout = timeout
        self._cache: OrderedDict[str, tuple[float, ...]] = OrderedDict()

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        if not self._api_key or any(not text.strip() for text in texts):
            raise IndexingError("embedding_unavailable")
        result: list[list[float]] = []
        try:
            for start in range(0, len(texts), self.batch_size):
                batch = list(texts[start : start + self.batch_size])
                response = await self._client.post(
                    ENDPOINT,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"model": MODEL, "input": batch, "encoding_format": "float"},
                    timeout=self.timeout,
                    follow_redirects=False,
                )
                response.raise_for_status()
                data = response.json()["data"]
                if len(data) != len(batch):
                    raise ValueError
                by_index: dict[int, list[float]] = {}
                for item in data:
                    index = item["index"]
                    raw = item["embedding"]
                    if (
                        type(index) is not int
                        or index not in range(len(batch))
                        or index in by_index
                        or not isinstance(raw, list)
                        or len(raw) != 1024
                        or any(type(v) not in (int, float) for v in raw)
                    ):
                        raise ValueError
                    vector = [float(v) for v in raw]
                    if not all(math.isfinite(v) for v in vector) or not any(vector):
                        raise ValueError
                    by_index[index] = vector
                result.extend(by_index[i] for i in range(len(batch)))
        except Exception:
            raise IndexingError("embedding_unavailable") from None
        return result

    def is_cached(self, text: str) -> bool:
        return text in self._cache

    async def embed_query(self, text: str) -> list[float]:
        if text in self._cache:
            self._cache.move_to_end(text)
            return list(self._cache[text])
        vector = (await self.embed_documents([text]))[0]
        if self.cache_size:
            self._cache[text] = tuple(vector)
            self._cache.move_to_end(text)
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
        return vector

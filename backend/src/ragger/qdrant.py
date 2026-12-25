"""Qdrant boundary: contract provisioning, externally supplied vectors and ACL.

Principal is trusted server context, never a request-body identity. The raw
client is private; all retrieval exposed here passes through acl_filter.
"""

import asyncio
import json
import math
from collections.abc import Awaitable, Callable, Mapping, Sequence
from importlib.resources import files
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator
from qdrant_client import AsyncQdrantClient
from qdrant_client import models as m
from qdrant_client.http.exceptions import UnexpectedResponse

from ragger.contracts.chunks import Chunk, chunk_from_index_payload
from ragger.contracts.index import IndexingError

CONTRACT = json.loads(files("ragger.contracts").joinpath("qdrant.json").read_text())
COLLECTION = str(CONTRACT["collection_name"])
DICTIONARY_POINT = "21c81dad-b388-5e81-a4cc-730c0c66bd91"


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    owner_id: str | None = Field(default=None, min_length=1)
    group_ids: tuple[str, ...]
    kind: Literal["local", "user", "api_key", "admin"] = "user"
    id: str | None = None

    @model_validator(mode="after")
    def identifiers(self) -> Self:
        if (self.owner_id is not None and not self.owner_id.strip()) or any(
            not g.strip() for g in self.group_ids
        ):
            raise ValueError("empty ACL identifier")
        return self


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    owner_id: str | None = None
    group_ids: tuple[str, ...] | None = None
    doc_ids: tuple[UUID, ...] | None = None
    # RG-METADATA-FILTERS: zawęża po metadanych dokumentu; nie dodaje dostępu.
    metadata: Mapping[str, str] | None = None


def acl_filter(principal: Principal | None, scope: Scope | None = None) -> m.Filter:
    """(owner OR groups) AND scope; incomplete ACL never grants access."""
    if principal is None:
        raise PermissionError("principal_required")
    if principal.kind == "admin":
        admin_required: list[m.Condition] = []
        if scope is not None:
            if scope.owner_id is not None:
                admin_required.append(
                    m.FieldCondition(
                        key="owner_id", match=m.MatchValue(value=scope.owner_id)
                    )
                )
            for key, values in (
                ("group_ids", scope.group_ids),
                ("doc_id", scope.doc_ids),
            ):
                if values is not None:
                    admin_required.append(
                        m.FieldCondition(
                            key=key, match=m.MatchAny(any=[str(v) for v in values])
                        )
                    )
        return m.Filter(must=admin_required)
    allowed: list[m.Condition] = []
    if principal.owner_id is not None:
        allowed.append(
            m.FieldCondition(
                key="owner_id", match=m.MatchValue(value=principal.owner_id)
            )
        )
    if principal.group_ids:
        allowed.append(
            m.FieldCondition(
                key="group_ids", match=m.MatchAny(any=list(principal.group_ids))
            )
        )
    if not allowed:
        raise PermissionError("principal_has_no_grants")
    required: list[m.Condition] = [m.Filter(should=allowed)]
    if scope is not None:
        if scope.owner_id is not None:
            required.append(
                m.FieldCondition(
                    key="owner_id", match=m.MatchValue(value=scope.owner_id)
                )
            )
        for key, values in (("group_ids", scope.group_ids), ("doc_id", scope.doc_ids)):
            if values is not None:
                required.append(
                    m.FieldCondition(
                        key=key, match=m.MatchAny(any=[str(v) for v in values])
                    )
                )
    if scope is not None and scope.metadata:
        for name, value in sorted(scope.metadata.items()):
            required.append(
                m.FieldCondition(
                    key=f"metadata.{name}", match=m.MatchValue(value=value)
                )
            )
    required.append(
        m.FieldCondition(key="group_ids", values_count=m.ValuesCount(gte=0))
    )
    must_not: list[m.Condition] = [
        m.IsNullCondition(is_null=m.PayloadField(key="owner_id")),
        m.IsEmptyCondition(is_empty=m.PayloadField(key="owner_id")),
        m.IsNullCondition(is_null=m.PayloadField(key="group_ids")),
        m.FieldCondition(key="searchable", match=m.MatchValue(value=False)),
        # D-148: warstwa analizy niewidoczna do publikacji; domyślna ukrywana po niej.
        m.FieldCondition(key="layer_hidden", match=m.MatchValue(value=True)),
    ]
    return m.Filter(must=required, must_not=must_not)


class ChunkVectors(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    dense: list[float] = Field(min_length=1024, max_length=1024)
    sparse: m.SparseVector

    @model_validator(mode="after")
    def valid(self) -> Self:
        if not all(math.isfinite(v) for v in self.dense) or not any(self.dense):
            raise ValueError("invalid dense vector")
        ids, values = self.sparse.indices, self.sparse.values
        if (
            len(ids) != len(values)
            or len(set(ids)) != len(ids)
            or any(i < 0 or i > 2**32 - 1 for i in ids)
            or not all(math.isfinite(v) and v >= 0 for v in values)
        ):
            raise ValueError("invalid sparse vector")
        return self


VectorProvider = Callable[[Sequence[Chunk]], Awaitable[Mapping[UUID, ChunkVectors]]]


class QdrantIndex:
    def __init__(
        self,
        client: AsyncQdrantClient,
        *,
        vector_provider: VectorProvider | None = None,
        collection_name: str = COLLECTION,
        dictionary_id: str | None = None,
    ) -> None:
        self._client = client
        self.collection_name = collection_name
        self.vector_provider = vector_provider
        self.ready = False
        self.dictionary_id = dictionary_id
        self._write_lock = asyncio.Lock()

    async def provision(self) -> None:
        """Create or verify; never recreate a mismatching collection."""
        self.ready = False
        if not await self._client.collection_exists(self.collection_name):
            try:
                await self._client.create_collection(
                    self.collection_name,
                    vectors_config={
                        k: m.VectorParams(**v) for k, v in CONTRACT["vectors"].items()
                    },
                    sparse_vectors_config={
                        k: m.SparseVectorParams(**v)
                        for k, v in CONTRACT["sparse_vectors"].items()
                    },
                )
            except UnexpectedResponse as exc:
                # Concurrent backend startup may have created the same collection.
                if exc.status_code != 409:
                    raise
        info = await self._client.get_collection(self.collection_name)
        dense = info.config.params.vectors
        sparse = info.config.params.sparse_vectors
        if (
            not isinstance(dense, dict)
            or set(dense) != {"dense"}
            or dense["dense"].size != CONTRACT["vectors"]["dense"]["size"]
            or dense["dense"].distance != m.Distance.COSINE
            or dense["dense"].multivector_config is not None
            or sparse is None
            or set(sparse) != {"sparse"}
            or sparse["sparse"].modifier != m.Modifier.IDF
        ):
            raise ValueError("collection schema mismatch")
        for field, kind in CONTRACT["payload_indexes"].items():
            existing = info.payload_schema.get(field)
            if existing is not None and existing.data_type.value != kind:
                raise ValueError("payload schema mismatch")
        if set(info.payload_schema) - set(CONTRACT["payload_indexes"]):
            raise ValueError("unexpected payload schema")
        for field, kind in CONTRACT["payload_indexes"].items():
            if field not in info.payload_schema:
                await self._client.create_payload_index(
                    self.collection_name, field, m.PayloadSchemaType(kind), wait=True
                )
        if self.dictionary_id is not None:
            try:
                marker = await self._client.retrieve(
                    self.collection_name, [DICTIONARY_POINT]
                )
                if marker:
                    if marker[0].payload != {"bm25_dictionary_id": self.dictionary_id}:
                        raise IndexingError("index_unavailable")
                else:
                    if (
                        await self._client.count(self.collection_name, exact=True)
                    ).count:
                        raise IndexingError("index_unavailable")
                    await self._client.upsert(
                        self.collection_name,
                        [
                            m.PointStruct(
                                id=DICTIONARY_POINT,
                                vector={},
                                payload={"bm25_dictionary_id": self.dictionary_id},
                            )
                        ],
                        wait=True,
                    )
            except Exception:
                raise IndexingError("index_unavailable") from None
        self.ready = True

    async def index_chunks(self, chunks: Sequence[Chunk]) -> None:
        # R0 has one backend writer. Serialize the owner check and write within it.
        async with self._write_lock:
            await self._index_chunks(chunks)

    async def index_analysis_chunks(
        self,
        chunks: Sequence[Chunk],
        *,
        analysis_id: str,
        metadata: Mapping[UUID, Mapping[str, str]] | None = None,
    ) -> None:
        """D-148: pozycje sesji jako ukryta warstwa (`layer_hidden`) do publikacji."""
        async with self._write_lock:
            await self._index_chunks(
                chunks,
                extra=lambda c: {
                    "analysis_id": analysis_id,
                    "layer_hidden": True,
                    **(
                        {"metadata": dict(metadata[c.chunk_id])}
                        if metadata and metadata.get(c.chunk_id)
                        else {}
                    ),
                },
            )

    async def set_chunks_hidden(
        self, chunk_ids: Sequence[UUID], *, hidden: bool
    ) -> None:
        """D-148: publikacja/rollback = przełączenie widoczności (bez embeddingu)."""
        ids: list[int | str | UUID] = [str(c) for c in chunk_ids]
        async with self._write_lock:
            try:
                for start in range(0, len(ids), 256):
                    result = await self._client.set_payload(
                        self.collection_name,
                        {"layer_hidden": hidden},
                        points=ids[start : start + 256],
                        wait=True,
                    )
                    if result.status != m.UpdateStatus.COMPLETED:
                        raise IndexingError("index_unavailable")
            except IndexingError:
                raise
            except Exception:
                raise IndexingError("index_unavailable") from None

    async def delete_chunks(self, chunk_ids: Sequence[UUID]) -> None:
        ids: list[int | str | UUID] = [str(c) for c in chunk_ids]
        if not ids:
            return
        async with self._write_lock:
            try:
                await self._client.delete(
                    self.collection_name,
                    points_selector=m.PointIdsList(points=ids),
                    wait=True,
                )
            except Exception:
                raise IndexingError("index_unavailable") from None

    async def delete_analysis(self, analysis_id: str) -> None:
        async with self._write_lock:
            try:
                await self._client.delete(
                    self.collection_name,
                    points_selector=m.FilterSelector(
                        filter=m.Filter(
                            must=[
                                m.FieldCondition(
                                    key="analysis_id",
                                    match=m.MatchValue(value=analysis_id),
                                )
                            ]
                        )
                    ),
                    wait=True,
                )
            except Exception:
                raise IndexingError("index_unavailable") from None

    async def _index_chunks(
        self,
        chunks: Sequence[Chunk],
        extra: Callable[[Chunk], Mapping[str, object]] | None = None,
    ) -> None:
        if not chunks:
            return
        chunks = tuple(chunks)
        ids = {c.chunk_id for c in chunks}
        if len(ids) != len(chunks):
            raise ValueError("duplicate chunk IDs")
        if not self.ready:
            raise IndexingError("index_unavailable")
        if self.vector_provider is None:
            raise IndexingError("embedding_unavailable")
        try:
            existing = await self._client.retrieve(
                self.collection_name,
                [str(c.chunk_id) for c in chunks],
                with_payload=True,
            )
            owners = {str(c.chunk_id): c.owner_id for c in chunks}
            if any(
                not p.payload or p.payload.get("owner_id") != owners[str(p.id)]
                for p in existing
            ):
                raise IndexingError("index_unavailable")
        except Exception:
            raise IndexingError("index_unavailable") from None
        try:
            supplied = await self.vector_provider(chunks)
        except Exception:
            raise IndexingError("embedding_unavailable") from None
        if set(supplied) != ids:
            raise ValueError("vector IDs must match chunk IDs")
        # Revalidate even mutable SDK vectors supplied by a trusted provider.
        vectors = {
            key: ChunkVectors.model_validate(value.model_dump())
            for key, value in supplied.items()
        }
        points = [
            m.PointStruct(
                id=str(c.chunk_id),
                payload={
                    **c.model_dump(mode="json"),
                    "searchable": True,
                    **(extra(c) if extra else {}),
                },
                vector={
                    "dense": vectors[c.chunk_id].dense,
                    "sparse": vectors[c.chunk_id].sparse,
                },
            )
            for c in chunks
        ]
        try:
            result = await self._client.upsert(self.collection_name, points, wait=True)
            if result.status != m.UpdateStatus.COMPLETED:
                raise IndexingError("index_unavailable")
            # Retrieve is internal write acknowledgement, never exposed as a read API.
            visible = await self._client.retrieve(
                self.collection_name,
                [str(c.chunk_id) for c in chunks],
                with_payload=True,
                with_vectors=True,
            )
            by_id = {str(p.id): p for p in visible}
            for point in points:
                actual = by_id.get(str(point.id))
                if (
                    actual is None
                    or actual.payload != point.payload
                    or not isinstance(actual.vector, dict)
                    or set(actual.vector) != {"dense", "sparse"}
                ):
                    raise IndexingError("index_unavailable")
        except Exception:
            raise IndexingError("index_unavailable") from None

    async def set_document_groups(self, doc_id: UUID, group_ids: Sequence[str]) -> None:
        """Re-grant a document's chunks by payload only (no re-embedding)."""
        groups = sorted(set(group_ids))
        if any(not g.strip() for g in groups):
            raise IndexingError("index_unavailable")
        async with self._write_lock:
            try:
                result = await self._client.set_payload(
                    self.collection_name,
                    {"group_ids": groups},
                    points=m.Filter(
                        must=[
                            m.FieldCondition(
                                key="doc_id", match=m.MatchValue(value=str(doc_id))
                            )
                        ]
                    ),
                    wait=True,
                )
            except Exception:
                raise IndexingError("index_unavailable") from None
        if result.status != m.UpdateStatus.COMPLETED:
            raise IndexingError("index_unavailable")

    async def set_document_metadata(
        self, doc_id: UUID, metadata: Mapping[str, str]
    ) -> None:
        """Attach owner-assigned metadata to a document's chunks (payload only)."""
        async with self._write_lock:
            try:
                result = await self._client.set_payload(
                    self.collection_name,
                    {"metadata": dict(metadata)},
                    points=m.Filter(
                        must=[
                            m.FieldCondition(
                                key="doc_id", match=m.MatchValue(value=str(doc_id))
                            )
                        ]
                    ),
                    wait=True,
                )
            except Exception:
                raise IndexingError("index_unavailable") from None
        if result.status != m.UpdateStatus.COMPLETED:
            raise IndexingError("index_unavailable")

    async def set_document_title(self, doc_id: UUID, title: str) -> None:
        """Rewrite `title`/`path` in a document's chunk payloads (no re-embedding)."""
        doc_filter = m.Filter(
            must=[m.FieldCondition(key="doc_id", match=m.MatchValue(value=str(doc_id)))]
        )
        async with self._write_lock:
            try:
                offset: str | UUID | int | None = None
                while True:
                    points, offset = await self._client.scroll(
                        self.collection_name,
                        scroll_filter=doc_filter,
                        limit=128,
                        offset=offset,
                        with_payload=["section"],
                        with_vectors=False,
                    )
                    for point in points:
                        section = (point.payload or {}).get("section")
                        path = title if section is None else f"{title} › {section}"
                        result = await self._client.set_payload(
                            self.collection_name,
                            {"title": title, "path": path},
                            points=[point.id],
                            wait=True,
                        )
                        if result.status != m.UpdateStatus.COMPLETED:
                            raise IndexingError("index_unavailable")
                    if offset is None:
                        break
            except IndexingError:
                raise
            except Exception:
                raise IndexingError("index_unavailable") from None

    async def set_document_searchable(self, doc_id: UUID, *, searchable: bool) -> None:
        doc_filter = m.Filter(
            must=[m.FieldCondition(key="doc_id", match=m.MatchValue(value=str(doc_id)))]
        )
        async with self._write_lock:
            try:
                result = await self._client.set_payload(
                    self.collection_name,
                    {"searchable": searchable},
                    points=doc_filter,
                    wait=True,
                )
            except Exception:
                raise IndexingError("index_unavailable") from None
        if result.status != m.UpdateStatus.COMPLETED:
            raise IndexingError("index_unavailable")

    async def delete_document_chunks(self, doc_id: UUID) -> None:
        doc_filter = m.Filter(
            must=[m.FieldCondition(key="doc_id", match=m.MatchValue(value=str(doc_id)))]
        )
        async with self._write_lock:
            try:
                result = await self._client.delete(
                    self.collection_name,
                    points_selector=m.FilterSelector(filter=doc_filter),
                    wait=True,
                )
            except Exception:
                raise IndexingError("index_unavailable") from None
        if result.status != m.UpdateStatus.COMPLETED:
            raise IndexingError("index_unavailable")

    async def get_chunk(self, chunk_id: UUID) -> Chunk | None:
        """Fetch one point by id; caller applies ACL (deny ≡ missing)."""
        if not self.ready:
            raise IndexingError("index_unavailable")
        try:
            points = await self._client.retrieve(
                self.collection_name,
                [str(chunk_id)],
                with_payload=True,
                with_vectors=False,
            )
        except Exception:
            raise IndexingError("index_unavailable") from None
        if not points:
            return None
        payload = points[0].payload
        if payload is None or payload.get("searchable") is False:
            return None
        if payload.get("layer_hidden") is True:
            return None
        try:
            return chunk_from_index_payload(payload)
        except Exception:
            return None

    async def list_chunks_for_document(
        self, doc_id: UUID, *, layer: Literal["active", "default"] = "active"
    ) -> list[Chunk]:
        """Scroll current searchable chunks of one document; caller applies ACL.

        `active` = to, co widzi wyszukiwanie (D-148); `default` = zwykły ingest."""
        if not self.ready:
            raise IndexingError("index_unavailable")
        chunks: list[Chunk] = []
        offset: str | UUID | int | None = None
        doc_filter = m.Filter(
            must=[m.FieldCondition(key="doc_id", match=m.MatchValue(value=str(doc_id)))]
        )
        try:
            while True:
                points, offset = await self._client.scroll(
                    self.collection_name,
                    scroll_filter=doc_filter,
                    limit=128,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for point in points:
                    payload = point.payload
                    if payload is None or payload.get("searchable") is False:
                        continue
                    if layer == "default" and payload.get("analysis_id"):
                        continue
                    if layer == "active" and payload.get("layer_hidden") is True:
                        continue
                    try:
                        chunks.append(chunk_from_index_payload(payload))
                    except Exception:
                        continue
                if offset is None:
                    break
        except IndexingError:
            raise
        except Exception:
            raise IndexingError("index_unavailable") from None
        return sorted(chunks, key=lambda c: (c.page or 0, c.chunk_id))

    async def query(
        self,
        *,
        principal: Principal | None,
        vector: list[float] | m.SparseVector,
        using: Literal["dense", "sparse"],
        scope: Scope | None = None,
        limit: int = 20,
    ) -> list[m.ScoredPoint]:
        query_filter = acl_filter(principal, scope)
        if not self.ready:
            raise IndexingError("index_unavailable")
        if not 1 <= limit <= 50 or using not in ("dense", "sparse"):
            raise ValueError("invalid query")
        if using == "dense":
            if (
                not isinstance(vector, list)
                or len(vector) != 1024
                or not all(math.isfinite(v) for v in vector)
                or not any(vector)
            ):
                raise ValueError("invalid query vector")
        elif not isinstance(vector, m.SparseVector):
            raise ValueError("invalid query vector")
        try:
            result = await self._client.query_points(
                self.collection_name,
                query=vector,
                using=using,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
                with_vectors=False,
            )
        except Exception:
            raise IndexingError("index_unavailable") from None
        return result.points

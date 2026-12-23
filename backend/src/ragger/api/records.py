"""API-06 (thin): index records without a file. One chunk per record, upsert by
`external_id` scoped to the authenticated client. No metadata or target yet (R5)."""

from __future__ import annotations

import hashlib
import logging
from typing import Annotated, Literal, Self
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, model_validator

from ragger.api.deps import app_state
from ragger.api.errors import GROUP_REQUIRED, api_error
from ragger.app_state import AppState
from ragger.auth.bootstrap import LOCAL_GROUP
from ragger.auth.deps import require_api_key_if_configured
from ragger.auth.keys import Principal
from ragger.contracts.chunks import Chunk
from ragger.contracts.index import IndexingError
from ragger.db.store import utc_now

router = APIRouter(prefix="/v1")
LOGGER = logging.getLogger(__name__)

RecordsWritePrincipal = Annotated[
    Principal, Depends(require_api_key_if_configured("write"))
]

MAX_RECORDS = 100


class RecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_id: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=20000)

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if not self.external_id.strip() or not self.title.strip():
            raise ValueError("blank external_id or title")
        if self.title.startswith("/") or "\\" in self.title:
            raise ValueError("invalid title")
        return self


class RecordsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    records: list[RecordIn] = Field(min_length=1, max_length=MAX_RECORDS)

    @model_validator(mode="after")
    def unique_external_ids(self) -> Self:
        ids = [r.external_id for r in self.records]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate external_id")
        return self


class RecordItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_id: str
    doc_id: UUID
    job_id: UUID | None
    status: Literal["indexed", "unchanged"]


class RecordsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[RecordItem]


def _content_hash(record: RecordIn) -> str:
    return hashlib.sha256(f"{record.title}\n{record.text}".encode()).hexdigest()


def _chunk(
    doc_id: UUID, record: RecordIn, *, owner_id: str, group_ids: tuple[str, ...]
) -> Chunk:
    return Chunk(
        chunk_id=uuid5(NAMESPACE_URL, f"ragger-record:{doc_id}"),
        doc_id=doc_id,
        title=record.title,
        page=1,
        page_end=None,
        section=None,
        path=record.title,
        kind="text",
        text=record.text,
        content_hash=hashlib.sha256(record.text.encode()).hexdigest(),
        owner_id=owner_id,
        group_ids=group_ids,
    )


@router.post("/records", response_model=RecordsResponse)
async def index_records(
    principal: RecordsWritePrincipal,
    body: RecordsRequest,
    state: Annotated[AppState, Depends(app_state)],
) -> RecordsResponse:
    # Stable per-principal owner scopes the external_id namespace and ACL.
    owner_id = principal.id
    groups = tuple(sorted(principal.group_ids)) or (
        (LOCAL_GROUP,) if principal.kind == "local" else ()
    )
    if not groups:
        raise api_error(
            422, GROUP_REQUIRED, "a record needs at least one group; the key has none"
        )
    # Reject the whole batch before any write if one record sits in the trash.
    for record in body.records:
        existing = state.store.record_document(owner_id, record.external_id)
        if existing is not None and existing[2]:
            raise api_error(
                409, "document_in_trash", "restore or purge the record first"
            )
    batch_id = uuid4()
    items: list[RecordItem] = []
    for record in body.records:
        content_hash = _content_hash(record)
        existing = state.store.record_document(owner_id, record.external_id)
        if existing is None:
            doc_id, job_id = uuid4(), uuid4()
            state.store.queue_document(
                doc_id=doc_id,
                job_id=job_id,
                batch_id=batch_id,
                filename=f"record-{doc_id}",
                title=record.title,
                content_hash=content_hash,
                storage_key=f"records/{doc_id}",
                created_at=utc_now(),
                group_ids=groups,
            )
            state.store.link_record(owner_id, record.external_id, doc_id)
        else:
            doc_id = existing[0]
            job = state.store.latest_job_for_doc(doc_id)
            if job is None:  # cannot happen: records always get a job on creation
                raise api_error(500, "error", "record without ingest job")
            job_id = job.job_id
            if existing[1] == content_hash and job.status == "completed":
                items.append(
                    RecordItem(
                        external_id=record.external_id,
                        doc_id=doc_id,
                        job_id=job_id,
                        status="unchanged",
                    )
                )
                continue
            state.store.update_record_content(
                doc_id, title=record.title, content_hash=content_hash
            )
            state.store.update_job(job_id, status="indexing", error_code=None)
        try:
            chunk = _chunk(
                doc_id,
                record,
                owner_id=owner_id,
                group_ids=groups,
            )
            await state.indexer.index_chunks([chunk])
        except IndexingError as exc:
            state.store.update_job(job_id, status="failed", error_code=exc.code)
            raise api_error(503, exc.code) from None
        state.store.update_job(job_id, status="completed", chunks_count=1)
        items.append(
            RecordItem(
                external_id=record.external_id,
                doc_id=doc_id,
                job_id=job_id,
                status="indexed",
            )
        )
    return RecordsResponse(items=items)

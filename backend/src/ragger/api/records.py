"""API-06: POST /v1/records — indeks tekstu bez pliku, upsert po external_id."""

from __future__ import annotations

import re
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from ragger.api.deps import app_state
from ragger.api.errors import api_error
from ragger.api.ingest import IngestWritePrincipal
from ragger.app_state import AppState
from ragger.db.store import LOCAL_OWNER
from ragger.storage import sha256_text, write_record_text

router = APIRouter(prefix="/v1")

_EXTERNAL_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class RecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_id: str = Field(min_length=1, max_length=128)
    title: str = Field(min_length=1, max_length=512)
    text: str = Field(min_length=1, max_length=500_000)


class RecordsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    records: list[RecordIn] = Field(min_length=1, max_length=50)


class RecordItemOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    external_id: str
    doc_id: UUID
    job_id: UUID | None
    status: Literal["queued", "unchanged"]


class RecordsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_id: UUID
    items: list[RecordItemOut]


@router.post("/records", status_code=202)
async def ingest_records(
    _principal: IngestWritePrincipal,
    state: Annotated[AppState, Depends(app_state)],
    body: RecordsRequest,
) -> RecordsResponse:
    batch_id = uuid4()
    items: list[RecordItemOut] = []
    for record in body.records:
        if not _EXTERNAL_ID.fullmatch(record.external_id):
            raise api_error(
                422,
                "validation_error",
                "external_id must be alphanumeric with . _ -",
            )
        content_hash = sha256_text(record.text)
        try:
            doc_id, job_id, status = state.store.plan_record_ingest(
                external_id=record.external_id,
                title=record.title.strip(),
                content_hash=content_hash,
                batch_id=batch_id,
                owner_id=LOCAL_OWNER,
            )
        except ValueError as exc:
            if str(exc) == "record_in_trash":
                raise api_error(
                    409, "document_in_trash", "record is in trash"
                ) from None
            raise
        if status == "queued":
            write_record_text(state.settings, doc_id, record.text)
            assert job_id is not None
            await state.worker.enqueue(job_id)
        items.append(
            RecordItemOut(
                external_id=record.external_id,
                doc_id=doc_id,
                job_id=job_id,
                status=status,
            )
        )
    return RecordsResponse(batch_id=batch_id, items=items)

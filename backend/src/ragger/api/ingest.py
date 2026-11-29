"""R0 ingest HTTP API (ING-01)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, ConfigDict
from starlette.responses import JSONResponse, StreamingResponse

from ragger.api.deps import app_state
from ragger.api.errors import ErrorBody, api_error
from ragger.app_state import AppState
from ragger.contracts.chunks import Chunk
from ragger.contracts.ingest import JobStatus
from ragger.db.store import LOCAL_OWNER, utc_now
from ragger.storage import (
    sha256_bytes,
    storage_key_for,
    validate_pdf_upload,
    write_pdf,
)

router = APIRouter(prefix="/v1")

HEARTBEAT_SECONDS = 15.0


class UploadError(BaseModel):
    model_config = ConfigDict(extra="forbid")
    error: str
    detail: str | None = None


class QueuedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str
    status: Literal["queued"] = "queued"
    doc_id: UUID
    job_id: UUID


class RejectedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str
    status: Literal["rejected"] = "rejected"
    error: UploadError


class UploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_id: UUID
    items: list[QueuedItem | RejectedItem]


class ChunkListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    items: list[Chunk]
    next_offset: int | None


def _basename(name: str) -> str:
    return name.replace("\\", "/").split("/")[-1]


def _sse_frame(event: str, payload: BaseModel | ErrorBody) -> str:
    data = payload.model_dump_json()
    return f"event: {event}\ndata: {data}\n\n"


async def _read_upload(file: UploadFile) -> tuple[str, bytes]:
    raw_name = file.filename or "upload.pdf"
    body = await file.read()
    return _basename(raw_name), body


@router.post("/documents", status_code=202)
async def upload_documents(
    state: Annotated[AppState, Depends(app_state)],
    files: Annotated[list[UploadFile] | None, File(alias="files[]")] = None,
) -> UploadResponse:
    if not files:
        raise api_error(422, "validation_error", "files[] is required")
    batch_id = uuid4()
    items: list[QueuedItem | RejectedItem] = []
    for upload in files:
        filename, body = await _read_upload(upload)
        rejection = validate_pdf_upload(
            filename=filename,
            content_type=upload.content_type,
            body=body,
        )
        if rejection:
            items.append(
                RejectedItem(
                    filename=filename,
                    error=UploadError(
                        error=rejection,
                        detail="file is not a valid PDF",
                    ),
                )
            )
            continue
        doc_id = uuid4()
        job_id = uuid4()
        title = filename.removesuffix(".pdf") or filename
        write_pdf(state.settings, doc_id, body)
        state.store.queue_document(
            doc_id=doc_id,
            job_id=job_id,
            batch_id=batch_id,
            filename=filename,
            title=title,
            content_hash=sha256_bytes(body),
            storage_key=storage_key_for(doc_id),
            created_at=utc_now(),
        )
        await state.worker.enqueue(job_id)
        items.append(QueuedItem(filename=filename, doc_id=doc_id, job_id=job_id))
    return UploadResponse(batch_id=batch_id, items=items)


@router.get("/jobs/{job_id}")
def get_job(
    job_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> JobStatus:
    job = state.store.get_job(job_id)
    if job is None:
        raise api_error(404, "not_found", "job not found")
    return job


@router.get("/jobs/{job_id}/events")
async def job_events(
    job_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> StreamingResponse:
    job = state.store.get_job(job_id)
    if job is None:
        raise api_error(404, "not_found", "job not found")

    async def event_stream() -> AsyncIterator[str]:
        current = job
        yield _sse_frame("status", current)
        if current.status in ("completed", "failed"):
            return
        queue = await state.hub.subscribe(job_id)
        try:
            while True:
                try:
                    update = await asyncio.wait_for(
                        queue.get(), timeout=HEARTBEAT_SECONDS
                    )
                except TimeoutError:
                    yield ": heartbeat\n\n"
                    continue
                yield _sse_frame("status", update)
                if update.status in ("completed", "failed"):
                    break
        finally:
            await state.hub.unsubscribe(job_id, queue)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/documents/{doc_id}/chunks")
def list_document_chunks(
    doc_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> ChunkListResponse:
    if not state.store.document_owned_by(doc_id, LOCAL_OWNER):
        raise api_error(404, "not_found", "document not found")
    status = state.store.get_job_status_for_doc(doc_id)
    if status != "completed":
        raise api_error(409, "document_not_ready", "ingest not completed")
    chunks = state.chunks_for_document(doc_id)
    page = chunks[offset : offset + limit]
    next_offset = offset + len(page)
    if next_offset >= len(chunks):
        next_offset_val = None
    else:
        next_offset_val = next_offset
    return ChunkListResponse(
        doc_id=doc_id,
        items=page,
        next_offset=next_offset_val,
    )


def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    if request.url.path == "/v1/documents" and request.method == "POST":
        return JSONResponse(
            status_code=422,
            content=ErrorBody(
                error="validation_error", detail="invalid request"
            ).model_dump(),
        )
    return JSONResponse(
        status_code=422,
        content=ErrorBody(
            error="validation_error",
            detail=json.dumps(exc.errors()),
        ).model_dump(),
    )


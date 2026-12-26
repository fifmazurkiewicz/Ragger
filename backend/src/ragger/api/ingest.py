"""R0 ingest HTTP API (ING-01)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, UploadFile
from fastapi.exceptions import HTTPException, RequestValidationError
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse, Response, StreamingResponse

from ragger.api.deps import app_state
from ragger.api.errors import GENERIC_CODES, GROUP_REQUIRED, ErrorBody, api_error
from ragger.api.job_view import job_status_for_api
from ragger.app_state import AppState
from ragger.auth.acl import (
    PERSONAL_GROUP_PREFIX,
    document_visible,
    foreign_groups,
    log_forbidden_group,
    personal_group,
)
from ragger.auth.bootstrap import LOCAL_GROUP
from ragger.auth.deps import require_api_key_if_configured
from ragger.auth.keys import Principal
from ragger.contracts.chunks import Chunk
from ragger.contracts.index import IndexingError
from ragger.contracts.ingest import Document, IngestJobTrace, JobStatus
from ragger.db.store import LOCAL_OWNER, utc_now
from ragger.doc_metadata import MetadataError, parse_metadata_json
from ragger.document_title import document_title
from ragger.ingest.trash import purge_document, restore_document, soft_delete_document
from ragger.manifest import manifest_entry
from ragger.storage import (
    document_suffix,
    remove_pdf,
    sha256_bytes,
    storage_key_for,
    validate_upload,
    write_pdf,
)

router = APIRouter(prefix="/v1")
LOGGER = logging.getLogger(__name__)

IngestReadPrincipal = Annotated[
    Principal, Depends(require_api_key_if_configured("read"))
]
IngestWritePrincipal = Annotated[
    Principal, Depends(require_api_key_if_configured("write"))
]

CatalogTarget = Literal["my", "group"]
IngestStatus = Literal[
    "queued", "parsing", "chunking", "indexing", "completed", "failed"
]

HEARTBEAT_SECONDS = 15.0
_IDEMPOTENCY_KEY = re.compile(r"[\x21-\x7e]{1,255}")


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
    version: int = Field(ge=1, default=1)
    replaces_version: int | None = Field(default=None, ge=1)


class RejectedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    filename: str
    status: Literal["rejected"] = "rejected"
    error: UploadError


class UnchangedItem(BaseModel):
    """Same name and content as an active, fully ingested document (ING-09)."""

    model_config = ConfigDict(extra="forbid")
    filename: str
    status: Literal["unchanged"] = "unchanged"
    doc_id: UUID


class ReplaceVersionQueued(BaseModel):
    """ING-09 thin: new version queued for an existing doc_id (PUT)."""

    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    status: Literal["queued"] = "queued"
    job_id: UUID
    version: int = Field(ge=1)
    replaces_version: int | None = Field(default=None, ge=1)


class ReplaceVersionUnchanged(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    status: Literal["unchanged"] = "unchanged"


ReplaceVersionResponse = ReplaceVersionQueued | ReplaceVersionUnchanged


class UploadResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    batch_id: UUID
    items: list[QueuedItem | RejectedItem | UnchangedItem]


class ChunkListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    items: list[Chunk]
    next_offset: int | None


class TrashDocumentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    deleted_at: str


class DocumentVersionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=1)
    job_id: UUID
    ingested_at: datetime


class DocumentSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document: Document
    ingest_status: str | None
    job_id: UUID | None
    version: int = Field(ge=1)
    title: str
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentSummary):
    version_history: list[DocumentVersionRecord] = Field(default_factory=list)


class DocumentListResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[DocumentSummary]


class DocumentIngestResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    job_id: UUID | None
    status: str | None
    trace: IngestJobTrace | None


def _document_version(state: AppState, doc_id: UUID) -> int:
    completed = state.store.completed_job_count(doc_id)
    return max(1, completed)


def _version_history(state: AppState, doc_id: UUID) -> list[DocumentVersionRecord]:
    jobs = state.store.list_completed_version_jobs(doc_id)
    return [
        DocumentVersionRecord(
            version=index,
            job_id=job.job_id,
            ingested_at=job.updated_at,
        )
        for index, job in enumerate(jobs, start=1)
    ]


def _document_summary(state: AppState, doc: Document) -> DocumentSummary:
    job = state.store.latest_job_for_doc(doc.doc_id)
    return DocumentSummary(
        document=doc,
        ingest_status=None if job is None else job.status,
        job_id=None if job is None else job.job_id,
        version=_document_version(state, doc.doc_id),
        title=doc.title,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


def _invalid_detail(rejection: str) -> str:
    return (
        "file is not a valid DOCX"
        if rejection == "invalid_docx"
        else ("file is not a valid PDF")
    )


def _basename(name: str) -> str:
    return name.replace("\\", "/").split("/")[-1]


def _document_visible(
    principal: Principal, doc: Document, target: CatalogTarget | None = None
) -> bool:
    """Catalog `target` filter on top of the ACL rule (ragger.auth.acl)."""
    private = (
        not doc.group_ids
        or any(group.startswith(PERSONAL_GROUP_PREFIX) for group in doc.group_ids)
        # D-142: local R0 uploads carry the `local` group but stay its private catalog.
        or (principal.kind == "local" and list(doc.group_ids) == [LOCAL_GROUP])
    )
    placement = "my" if private else "group"
    return (target is None or target == placement) and document_visible(
        principal, doc.owner_id, doc.group_ids
    )


def _get_visible_document(
    state: AppState, principal: Principal, doc_id: UUID
) -> Document:
    doc = state.store.get_document(doc_id, LOCAL_OWNER)
    if doc is None or not _document_visible(principal, doc):
        raise api_error(404, "not_found", "document not found")
    return doc


def _get_visible_job(state: AppState, principal: Principal, job_id: UUID) -> JobStatus:
    """A job is visible when its document is (404 otherwise, docs/acl.md).

    A document without groups (`/v1/records`, legacy R0 uploads) is outside the rule:
    its job status stays readable to any authenticated caller, as before F2, so the
    records caller can still poll its own job. The status carries no content."""
    job = state.store.get_job(job_id)
    doc = state.store.get_document(job.doc_id, LOCAL_OWNER) if job else None
    if job is None or doc is None:
        raise api_error(404, "not_found", "job not found")
    if doc.group_ids and not _document_visible(principal, doc):
        raise api_error(404, "not_found", "job not found")
    return job


def _sse_frame(event: str, payload: BaseModel | ErrorBody) -> str:
    data = payload.model_dump_json()
    return f"event: {event}\ndata: {data}\n\n"


async def _read_upload(file: UploadFile) -> tuple[str, bytes]:
    raw_name = file.filename or "upload.pdf"
    body = await file.read()
    return _basename(raw_name), body


@router.get(
    "/documents",
    responses={
        422: {"model": ErrorBody, "description": "Nieprawidłowa wartość filtra."}
    },
)
def list_documents(
    principal: IngestReadPrincipal,
    state: Annotated[AppState, Depends(app_state)],
    include_deleted: Annotated[bool, Query()] = False,
    status: Annotated[IngestStatus | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=200)] = None,
    target: Annotated[
        CatalogTarget | None,
        Query(
            description=(
                "Prywatny katalog wywołującego (my) lub widoczne dokumenty grupowe "
                "(group). Klucz API ma pusty katalog prywatny."
            )
        ),
    ] = None,
) -> DocumentListResponse:
    needle = q.strip().casefold() if q else ""
    docs = state.store.list_documents(LOCAL_OWNER, include_deleted=include_deleted)
    docs = [d for d in docs if _document_visible(principal, d, target)]
    if needle:
        docs = [
            d
            for d in docs
            if needle in d.filename.casefold() or needle in d.title.casefold()
        ]
    items = [_document_summary(state, doc) for doc in docs]
    if status is not None:
        items = [i for i in items if i.ingest_status == status]
    return DocumentListResponse(items=items)


@router.get("/documents/{doc_id}")
def get_document(
    principal: IngestReadPrincipal,
    doc_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> DocumentDetailResponse:
    doc = _get_visible_document(state, principal, doc_id)
    summary = _document_summary(state, doc)
    return DocumentDetailResponse(
        **summary.model_dump(),
        version_history=_version_history(state, doc_id),
    )


_INGEST_BUSY = frozenset({"queued", "parsing", "chunking", "indexing"})


async def _enqueue_document_version(
    state: AppState,
    *,
    doc_id: UUID,
    filename: str,
    body: bytes,
    content_hash: str,
    batch_id: UUID | None = None,
) -> tuple[UUID, int, int | None] | Literal["unchanged"]:
    """Queue ingest for an existing doc_id; returns job_id, version, replaces."""
    job = state.store.latest_job_for_doc(doc_id)
    if job is not None and job.status in _INGEST_BUSY:
        raise api_error(409, "document_not_ready", "ingest already in progress")
    doc = state.store.get_document(doc_id, LOCAL_OWNER)
    if (
        job is not None
        and job.status == "completed"
        and doc is not None
        and doc.content_hash == content_hash
    ):
        return "unchanged"
    completed = state.store.completed_job_count(doc_id)
    version = completed + 1
    replaces_version = completed if completed > 0 else None
    job_id = uuid4()
    batch = batch_id or uuid4()
    entry = manifest_entry(state.settings.ragger_manifest_path, content_hash)
    title = entry.title if entry else document_title(filename, body)
    try:
        write_pdf(state.settings, doc_id, body, document_suffix(filename))
        state.store.queue_document_version(
            doc_id=doc_id,
            job_id=job_id,
            batch_id=batch,
            filename=filename,
            title=title,
            content_hash=content_hash,
            created_at=utc_now(),
        )
        if entry:
            state.store.merge_document_metadata(doc_id, entry.metadata())
        await state.worker.enqueue(job_id)
    except LookupError:
        remove_pdf(state.settings, doc_id)
        raise api_error(404, "not_found", "document not found") from None
    except Exception:
        LOGGER.exception("Failed to queue new version for %s", doc_id)
        remove_pdf(state.settings, doc_id)
        raise api_error(503, "storage_error", "could not persist document") from None
    return job_id, version, replaces_version


@router.put(
    "/documents/{doc_id}",
    status_code=202,
    response_model=ReplaceVersionResponse,
)
async def replace_document_version(
    principal: IngestWritePrincipal,
    doc_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
    file: Annotated[UploadFile | None, File()] = None,
) -> ReplaceVersionResponse:
    """ING-09 thin: new PDF for an existing doc_id; chunks swapped after ingest."""
    if file is None:
        raise api_error(422, "validation_error", "file is required")
    doc = _get_visible_document(state, principal, doc_id)
    if doc.deleted_at is not None:
        raise api_error(409, "document_in_trash", "document is in trash")
    filename, body = await _read_upload(file)
    rejection = validate_upload(
        filename=filename,
        content_type=file.content_type,
        body=body,
    )
    if rejection:
        raise api_error(422, "validation_error", _invalid_detail(rejection))
    existing_key = state.store.document_storage_key(doc_id) or ""
    if not existing_key.endswith(document_suffix(filename)):
        raise api_error(422, "validation_error", "file type differs from document")
    content_hash = sha256_bytes(body)
    result = await _enqueue_document_version(
        state,
        doc_id=doc_id,
        filename=filename,
        body=body,
        content_hash=content_hash,
    )
    if result == "unchanged":
        return ReplaceVersionUnchanged(doc_id=doc_id, status="unchanged")
    job_id, version, replaces_version = result
    return ReplaceVersionQueued(
        doc_id=doc_id,
        job_id=job_id,
        version=version,
        replaces_version=replaces_version,
    )


@router.get("/documents/{doc_id}/ingest")
def get_document_ingest(
    principal: IngestReadPrincipal,
    doc_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> DocumentIngestResponse:
    _get_visible_document(state, principal, doc_id)
    job = state.store.latest_job_for_doc(doc_id)
    if job is None:
        raise api_error(404, "not_found", "ingest job not found")
    return DocumentIngestResponse(
        doc_id=doc_id,
        job_id=job.job_id,
        status=job.status,
        trace=job.trace,
    )


def _parse_target(raw: str) -> tuple[Literal["owner", "group"], list[str]]:
    """`owner` | `group:<id>` | JSON `{"kind": "private"|"owner"}` /
    `{"kind": "group", "group_ids": [...]}` (docs/ingest-api.md)."""
    text = raw.strip()
    if text in ("owner", "private"):
        return "owner", []
    if text.startswith("group:"):
        gid = text.removeprefix("group:").strip()
        if gid:
            return "group", [gid]
    elif text.startswith("{"):
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        if isinstance(data, dict):
            kind = data.get("kind")
            if kind in ("owner", "private") and set(data) == {"kind"}:
                return "owner", []
            groups = data.get("group_ids")
            if (
                kind == "group"
                and set(data) == {"kind", "group_ids"}
                and isinstance(groups, list)
                and groups
                and all(isinstance(g, str) and g.strip() for g in groups)
            ):
                return "group", [g.strip() for g in groups]
    raise api_error(
        422,
        "validation_error",
        "target must be owner, group:<id> or a target JSON object",
    )


def require_groups(groups: list[str]) -> list[str]:
    """D-142: a document needs at least one group; none means a document to delete."""
    if not groups:
        raise api_error(
            422,
            GROUP_REQUIRED,
            "a document needs at least one group; pick a target group",
        )
    return groups


def _upload_groups(
    principal: Principal, target: str | None, group_id: str | None
) -> list[str]:
    return require_groups(_resolve_upload_groups(principal, target, group_id))


def _resolve_upload_groups(
    principal: Principal, target: str | None, group_id: str | None
) -> list[str]:
    """ACL group_ids for new documents of this upload (stored and sent to Qdrant).

    No target keeps the pre-target behaviour: every membership group of the caller
    (local R0: the `local` group). An empty result is rejected by `_upload_groups`."""
    if target is not None and group_id is not None:
        raise api_error(422, "validation_error", "send either target or group_id")
    if group_id is not None:
        target = f"group:{group_id}"
    if target is None:
        if principal.kind == "local":
            return [LOCAL_GROUP]
        return sorted(
            g for g in principal.group_ids if not g.startswith(PERSONAL_GROUP_PREFIX)
        )
    kind, groups = _parse_target(target)
    if kind == "owner":
        if principal.kind == "api_key":
            raise api_error(
                403, "target_forbidden", "an API key has no private catalog"
            )
        return (
            [LOCAL_GROUP]
            if principal.kind == "local"
            else [personal_group(principal.id)]
        )
    if principal.kind not in ("local", "admin"):
        # A private catalog is targeted with `owner`, never as a group.
        shared = (
            g for g in principal.group_ids if not g.startswith(PERSONAL_GROUP_PREFIX)
        )
        foreign = foreign_groups(shared, groups)
        if foreign:
            log_forbidden_group(principal.kind, principal.id, foreign[0], uuid4().hex)
            raise api_error(
                403, "target_forbidden", "caller is not a member of the target group"
            )
    return sorted(set(groups))


@router.post("/documents", status_code=202, response_model=UploadResponse)
async def upload_documents(
    principal: IngestWritePrincipal,
    request: Request,
    state: Annotated[AppState, Depends(app_state)],
    files: Annotated[list[UploadFile] | None, File(alias="files[]")] = None,
    target: Annotated[str | None, Form(max_length=2000)] = None,
    group_id: Annotated[str | None, Form(max_length=200)] = None,
    metadata: Annotated[str | None, Form(max_length=1000)] = None,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> UploadResponse | Response:
    if not files:
        raise api_error(422, "validation_error", "files[] is required")
    groups = _upload_groups(principal, target, group_id)
    doc_metadata = _upload_metadata(metadata)
    if idempotency_key is None:
        return await _process_upload(state, files, groups=groups, metadata=doc_metadata)
    if not _IDEMPOTENCY_KEY.fullmatch(idempotency_key):
        raise api_error(
            422, "validation_error", "Idempotency-Key must be 1-255 printable ASCII"
        )
    owner_key = f"{principal.kind}:{principal.id}"
    fingerprint = await _fingerprint(files)
    if metadata is not None:
        fingerprint = hashlib.sha256(
            f"{fingerprint}|{json.dumps(doc_metadata, sort_keys=True)}".encode()
        ).hexdigest()
    if target is not None or group_id is not None:
        # Same files to another place is a different request; untargeted keys keep
        # their pre-target fingerprint.
        fingerprint = hashlib.sha256(
            f"{fingerprint}|{json.dumps(groups)}".encode()
        ).hexdigest()
    lock = request.app.state.__dict__.setdefault("idempotency_lock", asyncio.Lock())
    async with lock:  # two concurrent requests with one key must not both ingest
        stored = state.store.get_idempotent(owner_key, idempotency_key)
        if stored is not None:
            if stored[0] != fingerprint:
                raise api_error(
                    422,
                    "idempotency_key_reuse",
                    "this Idempotency-Key was used with different files",
                )
            return Response(
                content=stored[1],
                status_code=202,
                media_type="application/json",
                headers={"Idempotency-Replayed": "true"},
            )
        result = await _process_upload(
            state, files, groups=groups, metadata=doc_metadata
        )
        state.store.save_idempotent(
            owner_key, idempotency_key, fingerprint, result.model_dump_json()
        )
        return result


async def _fingerprint(files: list[UploadFile]) -> str:
    """Hash of (basename, content hash) per file, streamed so a big batch is never
    held in memory twice."""
    parts: list[list[str]] = []
    for upload in files:
        digest = hashlib.sha256()
        while chunk := await upload.read(1024 * 1024):
            digest.update(chunk)
        await upload.seek(0)
        parts.append([_basename(upload.filename or "upload.pdf"), digest.hexdigest()])
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


def _upload_metadata(raw: str | None) -> dict[str, str]:
    if raw is None:
        return {}
    try:
        return parse_metadata_json(raw)
    except MetadataError as exc:
        raise api_error(422, "validation_error", f"metadata: {exc}") from None


async def _process_upload(
    state: AppState,
    files: list[UploadFile],
    *,
    groups: list[str],
    metadata: dict[str, str] | None = None,
) -> UploadResponse:
    batch_id = uuid4()
    items: list[QueuedItem | RejectedItem | UnchangedItem] = []
    for upload in files:
        filename, body = await _read_upload(upload)
        rejection = validate_upload(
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
                        detail=_invalid_detail(rejection),
                    ),
                )
            )
            continue
        content_hash = sha256_bytes(body)
        existing = state.store.unchanged_document(
            LOCAL_OWNER, filename, content_hash, groups
        )
        if existing is not None:
            items.append(UnchangedItem(filename=filename, doc_id=existing))
            continue
        same_name = state.store.active_document_by_filename(
            LOCAL_OWNER, filename, groups
        )
        if same_name is not None:
            try:
                result = await _enqueue_document_version(
                    state,
                    doc_id=same_name,
                    filename=filename,
                    body=body,
                    content_hash=content_hash,
                    batch_id=batch_id,
                )
            except HTTPException as exc:
                detail = exc.detail
                code = (
                    detail.get("error", "error")
                    if isinstance(detail, dict)
                    else "error"
                )
                msg = (
                    detail.get("detail", str(detail))
                    if isinstance(detail, dict)
                    else str(detail)
                )
                items.append(
                    RejectedItem(
                        filename=filename,
                        error=UploadError(error=code, detail=msg),
                    )
                )
                continue
            if result == "unchanged":
                items.append(UnchangedItem(filename=filename, doc_id=same_name))
                continue
            job_id, version, replaces_version = result
            if metadata:
                state.store.merge_document_metadata(same_name, metadata)
            items.append(
                QueuedItem(
                    filename=filename,
                    doc_id=same_name,
                    job_id=job_id,
                    version=version,
                    replaces_version=replaces_version,
                )
            )
            continue
        doc_id = uuid4()
        job_id = uuid4()
        entry = manifest_entry(state.settings.ragger_manifest_path, content_hash)
        title = entry.title if entry else document_title(filename, body)
        try:
            write_pdf(state.settings, doc_id, body, document_suffix(filename))
            state.store.queue_document(
                doc_id=doc_id,
                job_id=job_id,
                batch_id=batch_id,
                filename=filename,
                title=title,
                content_hash=content_hash,
                storage_key=storage_key_for(doc_id, document_suffix(filename)),
                created_at=utc_now(),
                group_ids=groups,
                metadata={**(metadata or {}), **(entry.metadata() if entry else {})},
            )
            await state.worker.enqueue(job_id)
        except Exception:
            LOGGER.exception("Failed to queue %s", filename)
            remove_pdf(state.settings, doc_id)
            items.append(
                RejectedItem(
                    filename=filename,
                    error=UploadError(
                        error="storage_error",
                        detail="could not persist document",
                    ),
                )
            )
            continue
        items.append(
            QueuedItem(
                filename=filename,
                doc_id=doc_id,
                job_id=job_id,
                version=1,
            )
        )
    return UploadResponse(batch_id=batch_id, items=items)


@router.get("/jobs/{job_id}")
def get_job(
    principal: IngestReadPrincipal,
    job_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> JobStatus:
    job = _get_visible_job(state, principal, job_id)
    return job_status_for_api(state, job)


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(
    principal: IngestWritePrincipal,
    job_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> JobStatus:
    job = _get_visible_job(state, principal, job_id)
    if job.status in ("completed", "failed"):
        raise api_error(409, "job_not_cancellable", "job already finished")
    updated = state.store.request_job_cancel(job_id)
    if updated is None:
        raise api_error(404, "not_found", "job not found")
    view = job_status_for_api(state, updated)
    await state.hub.publish(view)
    return view


@router.get("/jobs/{job_id}/events")
async def job_events(
    principal: IngestReadPrincipal,
    job_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> StreamingResponse:
    _get_visible_job(state, principal, job_id)

    async def event_stream() -> AsyncIterator[str]:
        queue = await state.hub.subscribe(job_id)
        try:
            try:
                current = state.store.get_job(job_id)
                if current is None:
                    yield _sse_frame(
                        "error",
                        ErrorBody(error="not_found", detail="job not found"),
                    )
                    return
                snapshot_at = current.updated_at
                yield _sse_frame("status", job_status_for_api(state, current))
                if current.status in ("completed", "failed"):
                    return
                while True:
                    try:
                        update = await asyncio.wait_for(
                            queue.get(), timeout=HEARTBEAT_SECONDS
                        )
                    except TimeoutError:
                        yield ": heartbeat\n\n"
                        continue
                    if update.updated_at < snapshot_at:
                        continue
                    yield _sse_frame("status", job_status_for_api(state, update))
                    snapshot_at = update.updated_at
                    if update.status in ("completed", "failed"):
                        break
            except Exception:
                LOGGER.exception("SSE stream failure for job %s", job_id)
                yield _sse_frame(
                    "error",
                    ErrorBody(error="error", detail="stream interrupted"),
                )
        finally:
            await state.hub.unsubscribe(job_id, queue)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.delete(
    "/documents/{doc_id}",
    response_model=None,
    responses={
        200: {"model": TrashDocumentResponse},
        204: {"description": "purged"},
    },
)
async def delete_document(
    principal: IngestWritePrincipal,
    request: Request,
    doc_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
    purge: Annotated[bool, Query()] = False,
) -> TrashDocumentResponse | Response:
    _get_visible_document(state, principal, doc_id)
    analysis = getattr(request.app.state, "analyze_reindex", None)
    if purge:
        try:
            await purge_document(state, doc_id, analysis)
        except LookupError:
            raise api_error(404, "not_found", "document not found") from None
        except IndexingError:
            raise api_error(503, "index_unavailable", "index unavailable") from None
        return Response(status_code=204)
    try:
        await soft_delete_document(state, doc_id, analysis)
    except LookupError:
        raise api_error(404, "not_found", "document not found") from None
    except ValueError:
        raise api_error(409, "document_in_trash", "document already in trash") from None
    except IndexingError:
        raise api_error(503, "index_unavailable", "index unavailable") from None
    deleted = state.store.document_deleted_at(doc_id, LOCAL_OWNER)
    if deleted is None:
        raise api_error(500, "error", "trash state inconsistent")
    deleted_at = deleted.isoformat().replace("+00:00", "Z")
    return TrashDocumentResponse(doc_id=doc_id, deleted_at=deleted_at)


class DocumentGroupsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    group_ids: list[str]


@router.delete(
    "/documents/{doc_id}/groups/{group_id}",
    response_model=DocumentGroupsResponse,
    responses={
        403: {"description": "caller may not write to the group (target_forbidden)"},
        404: {"description": "document not visible, or not in that group"},
        409: {"description": "last_group: delete the document instead"},
        503: {"description": "index_unavailable; nothing was changed"},
    },
)
async def detach_document_group(
    principal: IngestWritePrincipal,
    doc_id: UUID,
    group_id: str,
    state: Annotated[AppState, Depends(app_state)],
) -> DocumentGroupsResponse:
    """Detach a document from one group (registry and index payload).

    Permission is the one for writing to the group: local/admin, or a caller that
    holds the group. The last group cannot be detached (every document needs one)."""
    doc = _get_visible_document(state, principal, doc_id)
    if principal.kind not in ("local", "admin"):
        held = (
            g for g in principal.group_ids if not g.startswith(PERSONAL_GROUP_PREFIX)
        )
        if foreign_groups(held, [group_id]):
            log_forbidden_group(principal.kind, principal.id, group_id, uuid4().hex)
            raise api_error(
                403, "target_forbidden", "caller is not a member of the group"
            )
    current = list(doc.group_ids)
    if group_id not in current:
        raise api_error(404, "not_found", "document is not in that group")
    remaining = [g for g in current if g != group_id]
    if not remaining:
        raise api_error(
            409,
            "last_group",
            "last group of the document; delete the document instead",
        )
    # Index first: on failure the registry is untouched and the call can be retried.
    try:
        await state.indexer.set_document_groups(doc_id, remaining)  # type: ignore[attr-defined]
    except IndexingError:
        raise api_error(503, "index_unavailable", "index unavailable") from None
    state.store.set_document_groups(doc_id, remaining)
    return DocumentGroupsResponse(doc_id=doc_id, group_ids=sorted(remaining))


@router.post("/documents/{doc_id}/restore")
async def restore_trashed_document(
    principal: IngestWritePrincipal,
    doc_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
) -> JSONResponse:
    doc = _get_visible_document(state, principal, doc_id)
    if not doc.group_ids:
        raise api_error(
            422,
            GROUP_REQUIRED,
            "document has no group; assign a group before restoring it",
        )
    try:
        await restore_document(state, doc_id)
    except LookupError:
        raise api_error(404, "not_found", "document not found") from None
    except ValueError:
        raise api_error(
            409, "document_not_in_trash", "document is not in trash"
        ) from None
    except IndexingError:
        raise api_error(503, "index_unavailable", "index unavailable") from None
    return JSONResponse(
        status_code=200, content={"doc_id": str(doc_id), "restored": True}
    )


@router.get("/documents/{doc_id}/chunks")
async def list_document_chunks(
    principal: IngestReadPrincipal,
    doc_id: UUID,
    state: Annotated[AppState, Depends(app_state)],
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> ChunkListResponse:
    _get_visible_document(state, principal, doc_id)
    if state.store.document_deleted_at(doc_id, LOCAL_OWNER) is not None:
        raise api_error(409, "document_in_trash", "document is in trash")
    job = state.store.latest_job_for_doc(doc_id)
    if job is None:
        raise api_error(404, "not_found", "document not found")
    if job.status == "failed":
        raise api_error(409, "document_not_ready", "ingest failed")
    if job.status != "completed":
        raise api_error(409, "document_not_ready", "ingest not completed")
    if job.chunks_count > 0 and not state.document_indexed(doc_id):
        raise api_error(
            503,
            "index_unavailable",
            "chunk index not available for this document",
        )
    try:
        chunks = await state.chunks_for_document(doc_id)
    except IndexingError:
        raise api_error(
            503,
            "index_unavailable",
            "chunk index not available for this document",
        ) from None
    if job.chunks_count > 0 and not chunks:
        raise api_error(
            503,
            "index_unavailable",
            "chunk index not available for this document",
        )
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
    safe = [
        {"loc": list(err.get("loc") or ()), "type": err.get("type")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=ErrorBody(
            error="validation_error",
            detail=json.dumps(safe),
        ).model_dump(),
    )


def starlette_http_exception_handler(
    _request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    detail = exc.detail
    if isinstance(detail, dict) and "error" in detail:
        return JSONResponse(status_code=exc.status_code, content=detail)
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorBody(
            error=GENERIC_CODES.get(exc.status_code, "error"), detail=str(detail)
        ).model_dump(),
        headers=exc.headers,
    )

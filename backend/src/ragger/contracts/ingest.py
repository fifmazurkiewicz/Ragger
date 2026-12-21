"""Public job snapshots and security-log allowlist."""

from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

IngestStage = Literal["parsing", "chunking", "indexing"]


class IngestStepMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pages: int | None = Field(default=None, ge=0)
    tables: int | None = Field(default=None, ge=0)
    chunks: int | None = Field(default=None, ge=0)


class IngestStepRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: IngestStage
    duration_ms: int = Field(ge=0)
    metrics: IngestStepMetrics = Field(default_factory=IngestStepMetrics)
    warnings: list[str] = Field(default_factory=list)


class IngestJobTrace(BaseModel):
    model_config = ConfigDict(extra="forbid")
    steps: list[IngestStepRecord] = Field(default_factory=list)


class JobStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: UUID
    batch_id: UUID
    doc_id: UUID
    status: Literal["queued", "parsing", "chunking", "indexing", "completed", "failed"]
    chunks_count: int = Field(ge=0)
    error_code: (
        Literal[
            "invalid_pdf",
            "invalid_docx",
            "parse_failed",
            "ingest_unavailable",
            "index_unavailable",
            "embedding_unavailable",
            "interrupted",
            "cancelled",
        ]
        | None
    )
    created_at: datetime
    updated_at: datetime
    trace: IngestJobTrace | None = None
    queue_position: int | None = Field(default=None, ge=1)
    cancel_requested: bool = False

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.status == "failed") != (self.error_code is not None):
            raise ValueError("failed requires error_code; other states forbid it")
        for dt in (self.created_at, self.updated_at):
            offset = dt.utcoffset()
            if offset is None or offset.total_seconds() != 0:
                raise ValueError("timestamps must be UTC")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at precedes created_at")
        return self


class SecurityLog(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event: Literal["forbidden_group"]
    principal_kind: Literal["local", "user", "api_key", "admin"]
    principal_id: str = Field(min_length=1)
    requested_group_id: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid")
    doc_id: UUID
    filename: str = Field(min_length=1)
    title: str = Field(min_length=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    owner_id: str = Field(min_length=1)
    group_ids: list[str]
    storage_key: str = Field(min_length=1)
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None = None

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if "/" in self.filename or "\\" in self.filename:
            raise ValueError("filename must be basename")
        if (
            self.storage_key.startswith("/")
            or ".." in self.storage_key
            or "\\" in self.storage_key
        ):
            raise ValueError("unsafe storage key")
        if not self.owner_id.strip() or any(not g.strip() for g in self.group_ids):
            raise ValueError("empty ACL identifier")
        if len(set(self.group_ids)) != len(self.group_ids):
            raise ValueError("duplicate groups")
        for timestamp in (self.created_at, self.updated_at):
            offset = timestamp.utcoffset()
            if offset is None or offset.total_seconds() != 0:
                raise ValueError("timestamps must be UTC")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at precedes created_at")
        return self

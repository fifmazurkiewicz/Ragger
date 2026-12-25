"""Shared ingest/index payload. No network or persistence side effects."""

import hashlib
import json
from collections.abc import Mapping
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Chunk(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    chunk_id: UUID
    doc_id: UUID
    title: str = Field(min_length=1)
    # None = no page model (DOCX, RG-docx-ingest): locate by `section` instead.
    page: int | None = Field(ge=1)
    page_end: int | None
    section: str | None
    path: str
    kind: Literal["text", "table"]
    text: str = Field(min_length=1)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    owner_id: str = Field(min_length=1)
    group_ids: tuple[str, ...]

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if not self.title.strip() or self.title.startswith("/") or "\\" in self.title:
            raise ValueError("invalid title")
        if self.page_end is not None and (
            self.page is None or self.page_end < self.page
        ):
            raise ValueError("page_end precedes page")
        if self.section is not None and not self.section.strip():
            raise ValueError("empty section")
        expected = (
            self.title if self.section is None else f"{self.title} › {self.section}"
        )
        if self.path != expected:
            raise ValueError("invalid path")
        if self.content_hash != hashlib.sha256(self.text.encode()).hexdigest():
            raise ValueError("content hash mismatch")
        if not self.owner_id.strip() or any(not g.strip() for g in self.group_ids):
            raise ValueError("empty ACL identifier")
        if len(set(self.group_ids)) != len(self.group_ids):
            raise ValueError("duplicate groups")
        return self


_INDEX_PAYLOAD_KEYS = frozenset(
    {"searchable", "metadata", "analysis_id", "layer_hidden"}
)


def chunk_from_index_payload(payload: Mapping[str, object] | None) -> Chunk:
    if payload is None:
        raise ValueError("missing payload")
    data = {k: v for k, v in payload.items() if k not in _INDEX_PAYLOAD_KEYS}
    return Chunk.model_validate_json(json.dumps(data, default=str))

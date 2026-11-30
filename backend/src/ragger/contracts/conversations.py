"""API-09: persisted conversation shapes (owner-scoped, never shared)."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: UUID
    title: str = Field(min_length=1)
    created_at: datetime
    updated_at: datetime
    turns: int = Field(ge=0)


class ConversationTurn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    seq: int = Field(ge=1)
    question: str
    answer: str
    abstain: bool
    trace_id: str | None
    created_at: datetime


class ConversationDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation: ConversationSummary
    items: list[ConversationTurn]


class ConversationList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ConversationSummary]

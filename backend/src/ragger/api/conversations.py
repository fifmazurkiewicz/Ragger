"""API-09: owner-scoped conversations (create, list, read, delete)."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict

from ragger.answer_api import conversation_owner_key
from ragger.api.deps import app_state
from ragger.api.errors import api_error
from ragger.app_state import AppState
from ragger.contracts.conversations import (
    ConversationDetail,
    ConversationList,
    ConversationSummary,
)
from ragger.db.store import NEW_CONVERSATION_TITLE
from ragger.search_api import PrincipalDep

router = APIRouter(prefix="/v1")


class CreatedConversation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: UUID


@router.post("/conversations", status_code=201, response_model=CreatedConversation)
def create_conversation(
    principal: PrincipalDep, state: Annotated[AppState, Depends(app_state)]
) -> CreatedConversation:
    owner = conversation_owner_key(principal)
    return CreatedConversation(
        conversation_id=state.store.create_conversation(owner, NEW_CONVERSATION_TITLE)
    )


@router.get("/conversations", response_model=ConversationList)
def list_conversations(
    principal: PrincipalDep, state: Annotated[AppState, Depends(app_state)]
) -> ConversationList:
    return ConversationList(
        items=state.store.list_conversations(conversation_owner_key(principal))
    )


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: UUID,
    principal: PrincipalDep,
    state: Annotated[AppState, Depends(app_state)],
) -> ConversationDetail:
    found = state.store.get_conversation(
        conversation_owner_key(principal), conversation_id
    )
    if found is None:
        raise api_error(404, "conversation_not_found")
    summary: ConversationSummary = found[0]
    return ConversationDetail(conversation=summary, items=found[1])


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: UUID,
    principal: PrincipalDep,
    state: Annotated[AppState, Depends(app_state)],
) -> Response:
    if not state.store.delete_conversation(
        conversation_owner_key(principal), conversation_id
    ):
        raise api_error(404, "conversation_not_found")
    return Response(status_code=204)

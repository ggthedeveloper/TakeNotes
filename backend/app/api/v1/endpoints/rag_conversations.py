"""Authenticated Phase RAG-6 multi-turn conversation endpoints."""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_secret_store
from app.core.config import Settings, get_settings
from app.db.models.rag import RAGConversation, RAGConversationMessage
from app.db.models.user import User
from app.db.session import get_db
from app.providers.secret_store import SecretStore
from app.schemas.rag import (
    RAGConversationCreateRequest,
    RAGConversationDetailResponse,
    RAGConversationListResponse,
    RAGConversationMessageCreateRequest,
    RAGConversationMessageResponse,
    RAGConversationSummaryResponse,
    RAGConversationTurnResponse,
    RAGConversationUpdateRequest,
    RAGGroundedClaimResponse,
    RAGPersistedCitationResponse,
)
from app.services.rag_conversation_service import RAGConversationService

router = APIRouter(prefix="/rag/conversations", tags=["RAG Conversations"])


def _parse_uuids(raw: str) -> list[UUID]:
    try:
        vals = json.loads(raw)
        return [UUID(str(v)) for v in vals] if isinstance(vals, list) else []
    except (json.JSONDecodeError, ValueError):
        return []


def _to_summary(conv: RAGConversation) -> RAGConversationSummaryResponse:
    return RAGConversationSummaryResponse(
        id=conv.id,
        title=conv.title,
        description=conv.description,
        status=conv.status,
        archived_at=conv.archived_at,
        course_ids=_parse_uuids(conv.course_ids_json),
        lecture_ids=_parse_uuids(conv.lecture_ids_json),
        summary_text=conv.summary_text,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def _to_message_response(
    msg: RAGConversationMessage,
    *,
    available_sources: set[UUID] | None = None,
) -> RAGConversationMessageResponse:
    try:
        raw_claims = json.loads(msg.grounded_claims_json)
        claims = [
            RAGGroundedClaimResponse.model_validate(item)
            for item in (raw_claims if isinstance(raw_claims, list) else [])
        ]
    except Exception:
        claims = []

    citations = [
        RAGPersistedCitationResponse(
            id=cit.id,
            citation_id=cit.citation_id,
            citation_origin=cit.citation_origin,
            source_id=cit.source_id,
            source_available=(
                cit.source_id in available_sources
                if available_sources is not None and cit.source_id is not None
                else cit.source_id is not None
            ),
            chunk_id=cit.chunk_id,
            chunk_key=cit.chunk_key,
            course_id=cit.course_id,
            course_name=cit.course_name,
            lecture_id=cit.lecture_id,
            lecture_title=cit.lecture_title,
            timestamp_label=cit.timestamp_label,
            start_time=cit.start_time,
            end_time=cit.end_time,
            start_char_offset=cit.start_char_offset,
            end_char_offset=cit.end_char_offset,
            transcript_excerpt=cit.transcript_excerpt,
        )
        for cit in msg.citations
    ]
    return RAGConversationMessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        sequence_number=msg.sequence_number,
        role=msg.role,
        content=msg.content,
        grounded_claims=claims,
        explanatory_notes=msg.explanatory_notes,
        insufficient_evidence=msg.insufficient_evidence,
        missing_information=msg.missing_information,
        verification_status=msg.verification_status,
        status=msg.status,
        provider=msg.provider,
        model=msg.model,
        is_external_provider=msg.is_external_provider,
        citations=citations,
        created_at=msg.created_at,
    )


@router.post(
    "",
    response_model=RAGConversationSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a persistent multi-turn academic conversation",
)
def create_conversation(
    payload: RAGConversationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RAGConversationSummaryResponse:
    conv = RAGConversationService(db, settings=settings).create_conversation(
        user_id=current_user.id,
        title=payload.title,
        description=payload.description,
        course_ids=payload.course_ids,
        lecture_ids=payload.lecture_ids,
    )
    return _to_summary(conv)


@router.get(
    "",
    response_model=RAGConversationListResponse,
    summary="List conversations owned by the current user",
)
def list_conversations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    include_archived: bool = Query(default=False),
    search: str | None = Query(default=None, max_length=120),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RAGConversationListResponse:
    items, total = RAGConversationService(db, settings=settings).list_conversations(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        include_archived=include_archived,
        search=search,
    )
    return RAGConversationListResponse(
        items=[_to_summary(c) for c in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{conversation_id}",
    response_model=RAGConversationDetailResponse,
    summary="Get a conversation and its persisted messages",
)
def get_conversation(
    conversation_id: UUID,
    message_limit: int = Query(default=100, ge=1, le=500),
    message_offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RAGConversationDetailResponse:
    conv, messages, total_msgs, available_sources = RAGConversationService(
        db, settings=settings
    ).get_conversation_with_messages(
        user_id=current_user.id,
        conversation_id=conversation_id,
        message_limit=message_limit,
        message_offset=message_offset,
    )
    return RAGConversationDetailResponse(
        conversation=_to_summary(conv),
        messages=[
            _to_message_response(m, available_sources=available_sources) for m in messages
        ],
        total_messages=total_msgs,
    )


@router.patch(
    "/{conversation_id}",
    response_model=RAGConversationSummaryResponse,
    summary="Rename, archive/unarchive, or update conversation scope",
)
def update_conversation(
    conversation_id: UUID,
    payload: RAGConversationUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RAGConversationSummaryResponse:
    conv = RAGConversationService(db, settings=settings).update_conversation(
        user_id=current_user.id,
        conversation_id=conversation_id,
        title=payload.title,
        description=payload.description,
        status=payload.status,
        course_ids=payload.course_ids,
        lecture_ids=payload.lecture_ids,
    )
    return _to_summary(conv)


@router.delete(
    "/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a conversation and its messages/citations",
)
def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    RAGConversationService(db, settings=settings).delete_conversation(
        user_id=current_user.id,
        conversation_id=conversation_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{conversation_id}/messages",
    response_model=RAGConversationSummaryResponse,
    summary="Clear messages in a conversation while keeping its metadata",
)
def clear_conversation_messages(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RAGConversationSummaryResponse:
    conv = RAGConversationService(db, settings=settings).clear_messages(
        user_id=current_user.id,
        conversation_id=conversation_id,
    )
    return _to_summary(conv)


@router.post(
    "/{conversation_id}/messages",
    response_model=RAGConversationTurnResponse,
    summary="Ask a question or follow-up inside a persistent conversation",
)
async def send_conversation_message(
    conversation_id: UUID,
    payload: RAGConversationMessageCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> RAGConversationTurnResponse:
    res = await RAGConversationService(
        db, settings=settings, secret_store=secret_store
    ).send_message(
        user_id=current_user.id,
        conversation_id=conversation_id,
        query=payload.query,
        mode=payload.mode,
        top_k=payload.top_k,
        course_ids=payload.course_ids,
        lecture_ids=payload.lecture_ids,
        provider=payload.provider,
        model=payload.model,
        allow_external_transmission=payload.allow_external_transmission,
    )
    avail = {c.source_id for c in res.assistant_message.citations if c.source_id is not None}
    return RAGConversationTurnResponse(
        conversation=_to_summary(res.conversation),
        user_message=_to_message_response(res.user_message),
        assistant_message=_to_message_response(res.assistant_message, available_sources=avail),
        standalone_query=res.standalone_query,
        depends_on_history=res.depends_on_history,
        needs_clarification=res.needs_clarification,
        history_tokens_used=res.history_tokens_used,
        context_tokens_used=res.context_tokens_used,
    )

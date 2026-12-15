"""Persistent multi-turn academic conversation service for Phase RAG-6."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException, BadRequestError, NotFoundError
from app.db.models.rag import RAGConversation, RAGConversationMessage, RAGMessageCitation
from app.db.models.source import Source
from app.providers.exceptions import ProviderError
from app.providers.registry import ProviderRegistry
from app.providers.secret_store import MacOSKeychainSecretStore, SecretStore
from app.rag.consent import validate_rag_provider_consent
from app.rag.context import ContextAssemblyConfig, ContextAssemblyService
from app.rag.conversation_context import (
    ConversationContextConfig,
    build_conversation_context,
    resolve_followup_query,
)
from app.rag.filters import validate_retrieval_filters
from app.rag.generator import RAGAnswerGenerator
from app.rag.retriever import RAGRetrievalService
from app.services.provider_manager_service import ProviderManagerService


def _parse_uuid_list(raw_json: str) -> list[uuid.UUID]:
    try:
        items = json.loads(raw_json)
        if not isinstance(items, list):
            return []
        return [uuid.UUID(str(x)) for x in items]
    except (json.JSONDecodeError, ValueError):
        return []


@dataclass(frozen=True)
class SendMessageResult:
    """Persisted user + assistant turn plus follow-up & budget diagnostics."""

    conversation: RAGConversation
    user_message: RAGConversationMessage
    assistant_message: RAGConversationMessage
    standalone_query: str
    depends_on_history: bool
    needs_clarification: bool
    history_tokens_used: int
    context_tokens_used: int


class RAGConversationService:
    """Manages user-owned multi-turn conversations, bounded history, and citations."""

    def __init__(
        self,
        db: Session,
        *,
        settings: Settings | None = None,
        secret_store: SecretStore | None = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.secret_store: SecretStore = secret_store or MacOSKeychainSecretStore()

    def _get_owned_conversation(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> RAGConversation:
        conv = self.db.scalar(
            select(RAGConversation).where(
                RAGConversation.id == conversation_id,
                RAGConversation.user_id == user_id,
            )
        )
        if conv is None:
            raise NotFoundError("Conversation not found.")
        return conv

    def create_conversation(
        self,
        *,
        user_id: uuid.UUID,
        title: str,
        description: str | None = None,
        course_ids: list[uuid.UUID] | None = None,
        lecture_ids: list[uuid.UUID] | None = None,
    ) -> RAGConversation:
        cleaned_title = " ".join(title.split()).strip()
        if not cleaned_title:
            raise BadRequestError("Conversation title cannot be empty.")

        filters = validate_retrieval_filters(
            self.db,
            user_id=user_id,
            project_ids=course_ids,
            lecture_ids=lecture_ids,
        )
        conv = RAGConversation(
            id=uuid.uuid4(),
            user_id=user_id,
            title=cleaned_title[:200],
            description=description.strip() if description else None,
            status="active",
            course_ids_json=json.dumps([str(x) for x in filters.project_ids]),
            lecture_ids_json=json.dumps([str(x) for x in filters.lecture_ids]),
            summary_up_to_seq=0,
        )
        self.db.add(conv)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def list_conversations(
        self,
        *,
        user_id: uuid.UUID,
        limit: int = 20,
        offset: int = 0,
        include_archived: bool = False,
        search: str | None = None,
    ) -> tuple[list[RAGConversation], int]:
        stmt = select(RAGConversation).where(RAGConversation.user_id == user_id)
        if not include_archived:
            stmt = stmt.where(RAGConversation.status == "active")
        if search and search.strip():
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(RAGConversation.title.ilike(pattern))

        total = int(
            self.db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        )
        items = list(
            self.db.scalars(
                stmt.order_by(RAGConversation.updated_at.desc(), RAGConversation.created_at.desc())
                .limit(limit)
                .offset(offset)
            )
        )
        return items, total

    def get_conversation_with_messages(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        message_limit: int = 100,
        message_offset: int = 0,
    ) -> tuple[RAGConversation, list[RAGConversationMessage], int, set[uuid.UUID]]:
        conv = self._get_owned_conversation(user_id=user_id, conversation_id=conversation_id)
        total_msgs = int(
            self.db.scalar(
                select(func.count(RAGConversationMessage.id)).where(
                    RAGConversationMessage.conversation_id == conv.id,
                    RAGConversationMessage.user_id == user_id,
                )
            )
            or 0
        )
        messages = list(
            self.db.scalars(
                select(RAGConversationMessage)
                .options(selectinload(RAGConversationMessage.citations))
                .where(
                    RAGConversationMessage.conversation_id == conv.id,
                    RAGConversationMessage.user_id == user_id,
                )
                .order_by(RAGConversationMessage.sequence_number.asc())
                .limit(message_limit)
                .offset(message_offset)
            )
        )

        # Check live source availability for citations so deleted sources are flagged explicitly.
        cited_source_ids = {
            c.source_id
            for m in messages
            for c in m.citations
            if c.source_id is not None
        }
        available_sources: set[uuid.UUID] = set()
        if cited_source_ids:
            available_sources = set(
                self.db.scalars(
                    select(Source.id).where(
                        Source.user_id == user_id,
                        Source.id.in_(list(cited_source_ids)),
                    )
                )
            )

        return conv, messages, total_msgs, available_sources

    def update_conversation(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
        course_ids: list[uuid.UUID] | None = None,
        lecture_ids: list[uuid.UUID] | None = None,
    ) -> RAGConversation:
        conv = self._get_owned_conversation(user_id=user_id, conversation_id=conversation_id)

        if title is not None:
            cleaned = " ".join(title.split()).strip()
            if not cleaned:
                raise BadRequestError("Conversation title cannot be empty.")
            conv.title = cleaned[:200]
        if description is not None:
            conv.description = description.strip() or None
        if status is not None:
            if status not in {"active", "archived"}:
                raise BadRequestError("Status must be 'active' or 'archived'.")
            conv.status = status
            conv.archived_at = datetime.now(UTC) if status == "archived" else None
        if course_ids is not None or lecture_ids is not None:
            next_courses = (
                course_ids if course_ids is not None else _parse_uuid_list(conv.course_ids_json)
            )
            next_lectures = (
                lecture_ids if lecture_ids is not None else _parse_uuid_list(conv.lecture_ids_json)
            )
            filters = validate_retrieval_filters(
                self.db,
                user_id=user_id,
                project_ids=next_courses,
                lecture_ids=next_lectures,
            )
            conv.course_ids_json = json.dumps([str(x) for x in filters.project_ids])
            conv.lecture_ids_json = json.dumps([str(x) for x in filters.lecture_ids])

        conv.updated_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    def delete_conversation(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> None:
        conv = self._get_owned_conversation(user_id=user_id, conversation_id=conversation_id)
        self.db.delete(conv)
        self.db.commit()

    def clear_messages(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
    ) -> RAGConversation:
        conv = self._get_owned_conversation(user_id=user_id, conversation_id=conversation_id)
        self.db.execute(
            delete(RAGConversationMessage).where(
                RAGConversationMessage.conversation_id == conv.id,
                RAGConversationMessage.user_id == user_id,
            )
        )
        conv.summary_text = None
        conv.summary_up_to_seq = 0
        conv.updated_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(conv)
        return conv

    async def send_message(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        query: str,
        mode: str = "hybrid",
        top_k: int = 8,
        course_ids: list[uuid.UUID] | None = None,
        lecture_ids: list[uuid.UUID] | None = None,
        provider: str | None = None,
        model: str | None = None,
        allow_external_transmission: bool = False,
    ) -> SendMessageResult:
        conv = self._get_owned_conversation(user_id=user_id, conversation_id=conversation_id)
        if conv.status == "archived":
            raise BadRequestError("Unarchive this conversation before sending new messages.")

        cleaned_query = " ".join(query.split()).strip()
        if not cleaned_query:
            raise BadRequestError("Message query cannot be empty.")

        # Resolve user LLM provider and enforce explicit consent BEFORE retrieval or DB writes.
        try:
            provider_name, resolved_model, llm_registry = ProviderManagerService(
                self.db, settings=self.settings, secret_store=self.secret_store
            ).resolve_runtime_for_user(
                user_id=user_id,
                requested_provider=provider,
                requested_model=model,
            )
        except ProviderError as exc:
            raise AppException(
                "Requested AI provider is unavailable or not configured.",
                status_code=503,
                code="llm_provider_unavailable",
            ) from exc

        ollama_remote = False
        if provider_name == "ollama":
            ollama_url = llm_registry._settings.OLLAMA_BASE_URL.lower()
            ollama_remote = not any(
                host in ollama_url for host in ("localhost", "127.0.0.1", "::1")
            )

        validate_rag_provider_consent(
            provider_name=provider_name,
            allow_external_transmission=allow_external_transmission,
            ollama_allow_remote=ollama_remote,
        )

        try:
            llm_provider = llm_registry.get_llm(provider_name, resolved_model)
        except ProviderError as exc:
            raise AppException(
                "Requested AI provider is unavailable.",
                status_code=503,
                code="llm_provider_unavailable",
            ) from exc

        # Load history scoped strictly to this conversation and user
        existing_messages = list(
            self.db.scalars(
                select(RAGConversationMessage)
                .options(selectinload(RAGConversationMessage.citations))
                .where(
                    RAGConversationMessage.conversation_id == conv.id,
                    RAGConversationMessage.user_id == user_id,
                )
                .order_by(RAGConversationMessage.sequence_number.asc())
            )
        )
        next_seq = (existing_messages[-1].sequence_number + 1) if existing_messages else 1

        effective_courses = (
            course_ids if course_ids is not None else _parse_uuid_list(conv.course_ids_json)
        )
        effective_lectures = (
            lecture_ids if lecture_ids is not None else _parse_uuid_list(conv.lecture_ids_json)
        )
        validate_retrieval_filters(
            self.db,
            user_id=user_id,
            project_ids=effective_courses,
            lecture_ids=effective_lectures,
        )

        followup = await resolve_followup_query(
            query=cleaned_query,
            recent_messages=existing_messages[-6:],
            llm_provider=llm_provider,
            allow_external_transmission=allow_external_transmission,
            ollama_allow_remote=ollama_remote,
        )
        ctx_bundle = await build_conversation_context(
            conversation=conv,
            all_messages=existing_messages,
            config=ConversationContextConfig(),
            llm_provider=llm_provider,
            allow_external_transmission=allow_external_transmission,
            ollama_allow_remote=ollama_remote,
        )

        user_msg = RAGConversationMessage(
            id=uuid.uuid4(),
            conversation_id=conv.id,
            user_id=user_id,
            sequence_number=next_seq,
            role="user",
            content=cleaned_query,
            status="completed",
        )
        self.db.add(user_msg)

        if followup.needs_clarification:
            clarify_text = followup.clarification_prompt or (
                "Could you clarify which lecture concept you are referring to?"
            )
            assistant_msg = RAGConversationMessage(
                id=uuid.uuid4(),
                conversation_id=conv.id,
                user_id=user_id,
                sequence_number=next_seq + 1,
                role="assistant",
                content=clarify_text,
                insufficient_evidence=True,
                missing_information=clarify_text,
                verification_status="clarification_requested",
                status="completed",
                provider=provider_name,
                model=resolved_model,
                is_external_provider=False,
            )
            self.db.add(assistant_msg)
            conv.updated_at = datetime.now(UTC)
            self.db.commit()
            self.db.refresh(user_msg)
            self.db.refresh(assistant_msg)
            return SendMessageResult(
                conversation=conv,
                user_message=user_msg,
                assistant_message=assistant_msg,
                standalone_query=followup.standalone_query,
                depends_on_history=followup.depends_on_history,
                needs_clarification=True,
                history_tokens_used=ctx_bundle.history_tokens,
                context_tokens_used=0,
            )

        embedding_provider = None
        if mode in {"hybrid", "semantic"}:
            try:
                embedding_provider = ProviderRegistry(self.settings).get_embedding(
                    self.settings.RAG_EMBEDDING_PROVIDER
                )
            except ProviderError as exc:
                self.db.rollback()
                raise AppException(
                    "Configured embedding provider is unavailable.",
                    status_code=503,
                    code="embedding_provider_unavailable",
                ) from exc

        retrieval_output = await RAGRetrievalService(settings=self.settings).retrieve(
            self.db,
            user_id=user_id,
            query=followup.standalone_query,
            embedding_provider=embedding_provider,
            mode=mode,  # type: ignore[arg-type]
            top_k=top_k,
            course_ids=effective_courses,
            lecture_ids=effective_lectures,
        )

        assembled = ContextAssemblyService(
            ContextAssemblyConfig(
                max_context_tokens=self.settings.RAG_MAX_CONTEXT_TOKENS,
                reserved_output_tokens=self.settings.RAG_RESERVED_OUTPUT_TOKENS,
                max_evidence_chunks=min(top_k, self.settings.RAG_MAX_EVIDENCE_CHUNKS),
                max_chunks_per_lecture=self.settings.RAG_MAX_CHUNKS_PER_LECTURE,
                max_chunks_per_source=self.settings.RAG_MAX_CHUNKS_PER_SOURCE,
                min_retrieval_score=self.settings.RAG_MIN_RETRIEVAL_SCORE,
            )
        ).assemble(retrieval_output.results)

        try:
            generated = await RAGAnswerGenerator().generate(
                query=followup.standalone_query,
                detected_language=retrieval_output.detected_language,
                assembled=assembled,
                llm_provider=llm_provider,
                model=resolved_model,
                allow_external_transmission=allow_external_transmission,
                ollama_allow_remote=ollama_remote,
                has_filters=bool(effective_courses or effective_lectures),
                conversation_context=ctx_bundle,
                allow_semantic_sufficiency_override=(
                    retrieval_output.diagnostics.provider not in {None, "mock"}
                ),
                original_query=cleaned_query,
            )
        except ProviderError as exc:
            self.db.rollback()
            raise AppException(
                "AI answer generation failed for the selected provider.",
                status_code=503,
                code="llm_generation_failed",
            ) from exc

        assistant_msg = RAGConversationMessage(
            id=uuid.uuid4(),
            conversation_id=conv.id,
            user_id=user_id,
            sequence_number=next_seq + 1,
            role="assistant",
            content=generated.answer_text,
            grounded_claims_json=json.dumps(
                [
                    {"statement": c.statement, "citation_ids": c.citation_ids}
                    for c in generated.grounded_claims
                ]
            ),
            explanatory_notes=generated.explanatory_notes,
            insufficient_evidence=generated.insufficient_evidence,
            missing_information=generated.missing_information,
            verification_status=generated.verification_status,
            status="completed",
            provider=generated.provider,
            model=generated.model,
            is_external_provider=generated.is_external_provider,
            token_usage_json=json.dumps(generated.usage),
        )
        self.db.add(assistant_msg)
        self.db.flush()

        for cit in generated.citations:
            self.db.add(
                RAGMessageCitation(
                    id=uuid.uuid4(),
                    message_id=assistant_msg.id,
                    conversation_id=conv.id,
                    user_id=user_id,
                    citation_id=cit.citation_id,
                    citation_origin="current_retrieval",
                    source_id=cit.source_id,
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
                    transcript_excerpt=cit.transcript_text,
                )
            )

        if ctx_bundle.updated_summary_text is not None:
            conv.summary_text = ctx_bundle.updated_summary_text
            conv.summary_up_to_seq = ctx_bundle.updated_summary_up_to_seq or 0

        # Auto-name untitled/default conversations on first turn
        if not existing_messages and conv.title.lower() in {"new conversation", "untitled"}:
            conv.title = cleaned_query[:80]

        conv.updated_at = datetime.now(UTC)
        self.db.commit()
        self.db.refresh(conv)
        self.db.refresh(user_msg)
        self.db.refresh(assistant_msg)

        return SendMessageResult(
            conversation=conv,
            user_message=user_msg,
            assistant_message=assistant_msg,
            standalone_query=followup.standalone_query,
            depends_on_history=followup.depends_on_history,
            needs_clarification=False,
            history_tokens_used=ctx_bundle.history_tokens,
            context_tokens_used=assembled.total_tokens,
        )

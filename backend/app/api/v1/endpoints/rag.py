"""Authenticated Phase RAG-2 retrieval endpoint."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, get_secret_store
from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.db.models.user import User
from app.db.session import get_db
from app.providers.exceptions import ProviderError
from app.providers.registry import ProviderRegistry
from app.providers.secret_store import SecretStore
from app.rag.context import ContextAssemblyConfig, ContextAssemblyService
from app.rag.generator import RAGAnswerGenerator, validate_rag_provider_consent
from app.rag.retriever import RAGRetrievalService
from app.schemas.rag import (
    RAGAskRequest,
    RAGAskResponse,
    RAGCitationResponse,
    RAGContextBudgetDiagnostics,
    RAGGroundedClaimResponse,
    RAGRetrieveRequest,
    RAGRetrieveResponse,
    RetrievalDiagnosticsResponse,
    RetrievalItemDiagnostics,
    RetrievedChunkResponse,
)
from app.services.provider_manager_service import ProviderManagerService

router = APIRouter(prefix="/rag", tags=["RAG Retrieval"])


def _to_diagnostics_response(diag) -> RetrievalDiagnosticsResponse:
    return RetrievalDiagnosticsResponse(
        query_ms=diag.query_ms,
        lexical_ms=diag.lexical_ms,
        semantic_ms=diag.semantic_ms,
        fusion_ms=diag.fusion_ms,
        total_ms=diag.total_ms,
        lexical_candidates=diag.lexical_candidates,
        semantic_candidates=diag.semantic_candidates,
        scanned_vectors=diag.scanned_vectors,
        skipped_invalid_vectors=diag.skipped_invalid_vectors,
        rrf_k=diag.rrf_k,
        provider=diag.provider,
        model=diag.model,
        warnings=diag.warnings,
        query_types=diag.query_types,
        query_variants=diag.query_variants,
        decomposed_subqueries=diag.decomposed_subqueries,
        rrf_candidates=diag.rrf_candidates,
        reranking_enabled=diag.reranking_enabled,
        reranking_applied=diag.reranking_applied,
        rerank_ms=diag.rerank_ms,
        diversity_filtered=diag.diversity_filtered,
    )


@router.post(
    "/retrieve",
    response_model=RAGRetrieveResponse,
    summary="Retrieve source-grounded lecture chunks across owned courses",
)
async def retrieve_knowledge(
    payload: RAGRetrieveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RAGRetrieveResponse:
    embedding_provider = None
    if payload.mode in {"hybrid", "semantic"}:
        try:
            embedding_provider = ProviderRegistry(settings).get_embedding(
                settings.RAG_EMBEDDING_PROVIDER
            )
        except ProviderError as exc:
            raise AppException(
                "Configured embedding provider is unavailable.",
                status_code=503,
                code="embedding_provider_unavailable",
            ) from exc

    service = RAGRetrievalService(settings=settings)
    try:
        output = await service.retrieve(
            db,
            user_id=current_user.id,
            query=payload.query,
            embedding_provider=embedding_provider,
            mode=payload.mode,
            top_k=payload.top_k,
            course_ids=payload.course_ids,
            source_ids=payload.source_ids,
            lecture_ids=payload.lecture_ids,
            semantic_candidates=payload.semantic_candidates,
            lexical_candidates=payload.lexical_candidates,
            rrf_k=payload.rrf_k,
            enable_query_intelligence=payload.enable_query_intelligence,
            enable_expansion=payload.enable_expansion,
            enable_decomposition=payload.enable_decomposition,
            enable_reranking=payload.enable_reranking,
        )
    except ProviderError as exc:
        raise AppException(
            "Configured embedding provider is unavailable for local retrieval.",
            status_code=503,
            code="embedding_provider_unavailable",
        ) from exc

    return RAGRetrieveResponse(
        query=output.query,
        normalized_query=output.normalized_query,
        detected_language=output.detected_language,
        mode=output.mode,
        total_results=len(output.results),
        results=[
            RetrievedChunkResponse(
                chunk_id=item.chunk_id,
                chunk_key=item.chunk_key,
                source_id=item.source_id,
                course_id=item.course_id,
                course_name=item.course_name,
                lecture_id=item.lecture_id,
                lecture_title=item.lecture_title,
                transcript_text=item.transcript_text,
                start_time=item.start_time,
                end_time=item.end_time,
                start_char_offset=item.start_char_offset,
                end_char_offset=item.end_char_offset,
                sequence_number=item.sequence_number,
                segment_ids=item.segment_ids,
                language=item.language,
                score=item.score,
                retrieval_method=item.retrieval_method,
                source_type=item.source_type,
                document_filename=item.document_filename,
                page_start=item.page_start,
                page_end=item.page_end,
                diagnostics=RetrievalItemDiagnostics(
                    semantic_rank=item.semantic_rank,
                    semantic_score=item.semantic_score,
                    lexical_rank=item.lexical_rank,
                    lexical_score=item.lexical_score,
                    contributing_branches=item.contributing_branches,
                ),
            )
            for item in output.results
        ],
        diagnostics=_to_diagnostics_response(output.diagnostics),
    )


def _to_diagnostics_response(diag) -> RetrievalDiagnosticsResponse:
    return RetrievalDiagnosticsResponse(
        query_ms=diag.query_ms,
        lexical_ms=diag.lexical_ms,
        semantic_ms=diag.semantic_ms,
        fusion_ms=diag.fusion_ms,
        total_ms=diag.total_ms,
        lexical_candidates=diag.lexical_candidates,
        semantic_candidates=diag.semantic_candidates,
        scanned_vectors=diag.scanned_vectors,
        skipped_invalid_vectors=diag.skipped_invalid_vectors,
        rrf_k=diag.rrf_k,
        provider=diag.provider,
        model=diag.model,
        warnings=diag.warnings,
        query_types=diag.query_types,
        query_variants=diag.query_variants,
        decomposed_subqueries=diag.decomposed_subqueries,
        rrf_candidates=diag.rrf_candidates,
        reranking_enabled=diag.reranking_enabled,
        reranking_applied=diag.reranking_applied,
        rerank_ms=diag.rerank_ms,
        diversity_filtered=diag.diversity_filtered,
    )


@router.post(
    "/ask",
    response_model=RAGAskResponse,
    summary="Answer a question grounded in the authenticated user's indexed lectures",
)
async def ask_library(
    payload: RAGAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    secret_store: SecretStore = Depends(get_secret_store),
) -> RAGAskResponse:
    # Resolve user-configured LLM provider & validate explicit consent BEFORE retrieval/LLM.
    try:
        provider_name, resolved_model, llm_registry = ProviderManagerService(
            db, settings=settings, secret_store=secret_store
        ).resolve_runtime_for_user(
            user_id=current_user.id,
            requested_provider=payload.provider,
            requested_model=payload.model,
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
        allow_external_transmission=payload.allow_external_transmission,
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

    embedding_provider = None
    if payload.mode in {"hybrid", "semantic"}:
        try:
            embedding_provider = ProviderRegistry(settings).get_embedding(
                settings.RAG_EMBEDDING_PROVIDER
            )
        except ProviderError as exc:
            raise AppException(
                "Configured embedding provider is unavailable.",
                status_code=503,
                code="embedding_provider_unavailable",
            ) from exc

    retrieval_service = RAGRetrievalService(settings=settings)
    try:
        retrieval_output = await retrieval_service.retrieve(
            db,
            user_id=current_user.id,
            query=payload.query,
            embedding_provider=embedding_provider,
            mode=payload.mode,
            top_k=payload.top_k,
            course_ids=payload.course_ids,
            source_ids=payload.source_ids,
            lecture_ids=payload.lecture_ids,
            enable_query_intelligence=payload.enable_query_intelligence,
            enable_expansion=payload.enable_expansion,
            enable_decomposition=payload.enable_decomposition,
            enable_reranking=payload.enable_reranking,
        )
    except ProviderError as exc:
        raise AppException(
            "Configured embedding provider is unavailable for local retrieval.",
            status_code=503,
            code="embedding_provider_unavailable",
        ) from exc

    ctx_cfg = ContextAssemblyConfig(
        max_context_tokens=settings.RAG_MAX_CONTEXT_TOKENS,
        reserved_output_tokens=settings.RAG_RESERVED_OUTPUT_TOKENS,
        max_evidence_chunks=min(payload.top_k, settings.RAG_MAX_EVIDENCE_CHUNKS),
        max_chunks_per_lecture=settings.RAG_MAX_CHUNKS_PER_LECTURE,
        max_chunks_per_source=settings.RAG_MAX_CHUNKS_PER_SOURCE,
        min_retrieval_score=(
            payload.min_retrieval_score
            if payload.min_retrieval_score is not None
            else settings.RAG_MIN_RETRIEVAL_SCORE
        ),
    )
    assembled = ContextAssemblyService(ctx_cfg).assemble(retrieval_output.results)

    has_filters = bool(payload.course_ids or payload.source_ids or payload.lecture_ids)
    try:
        generated = await RAGAnswerGenerator().generate(
            query=retrieval_output.normalized_query,
            detected_language=retrieval_output.detected_language,
            assembled=assembled,
            llm_provider=llm_provider,
            model=resolved_model,
            allow_external_transmission=payload.allow_external_transmission,
            ollama_allow_remote=ollama_remote,
            has_filters=has_filters,
            allow_semantic_sufficiency_override=(
                retrieval_output.diagnostics.provider not in {None, "mock"}
            ),
        )
    except ProviderError as exc:
        raise AppException(
            "AI answer generation failed for the selected provider.",
            status_code=503,
            code="llm_generation_failed",
        ) from exc

    return RAGAskResponse(
        query=retrieval_output.query,
        normalized_query=retrieval_output.normalized_query,
        detected_language=retrieval_output.detected_language,
        answer_text=generated.answer_text,
        grounded_claims=[
            RAGGroundedClaimResponse(
                statement=claim.statement,
                citation_ids=claim.citation_ids,
            )
            for claim in generated.grounded_claims
        ],
        explanatory_notes=generated.explanatory_notes,
        citations=[
            RAGCitationResponse(
                citation_id=cit.citation_id,
                chunk_id=cit.chunk_id,
                chunk_key=cit.chunk_key,
                source_id=cit.source_id,
                course_id=cit.course_id,
                course_name=cit.course_name,
                lecture_id=cit.lecture_id,
                lecture_title=cit.lecture_title,
                timestamp_label=cit.timestamp_label,
                start_time=cit.start_time,
                end_time=cit.end_time,
                start_char_offset=cit.start_char_offset,
                end_char_offset=cit.end_char_offset,
                transcript_text=cit.transcript_text,
            )
            for cit in generated.citations
        ],
        insufficient_evidence=generated.insufficient_evidence,
        missing_information=generated.missing_information,
        conflicting_evidence_notes=generated.conflicting_evidence_notes,
        verification_status=generated.verification_status,
        invalid_citations_removed=generated.invalid_citations_removed,
        provider=generated.provider,
        model=generated.model,
        is_external_provider=generated.is_external_provider,
        generation_ms=generated.generation_ms,
        context_diagnostics=RAGContextBudgetDiagnostics(
            selected_chunks=len(assembled.selected_evidence),
            excluded_chunks=len(assembled.excluded_evidence),
            context_tokens_used=assembled.total_tokens,
            context_token_budget=assembled.budget_tokens,
            reserved_output_tokens=assembled.reserved_output_tokens,
        ),
        retrieval_diagnostics=_to_diagnostics_response(retrieval_output.diagnostics),
    )

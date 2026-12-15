"""Pydantic request and response schemas for Phase RAG-2 retrieval."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class RAGRetrieveRequest(BaseModel):
    """Authenticated hybrid retrieval query request."""

    query: str = Field(..., min_length=1, max_length=4000)
    mode: Literal["hybrid", "semantic", "lexical"] = "hybrid"
    top_k: int = Field(default=10, ge=1, le=100)
    course_ids: list[UUID] = Field(default_factory=list, max_length=50)
    source_ids: list[UUID] = Field(default_factory=list, max_length=50)
    lecture_ids: list[UUID] = Field(default_factory=list, max_length=100)
    semantic_candidates: int | None = Field(default=None, ge=1, le=200)
    lexical_candidates: int | None = Field(default=None, ge=1, le=200)
    rrf_k: int | None = Field(default=None, ge=1, le=200)
    enable_query_intelligence: bool | None = None
    enable_expansion: bool | None = None
    enable_decomposition: bool | None = None
    enable_reranking: bool | None = None


class RetrievalItemDiagnostics(BaseModel):
    """Per-item ranking provenance across semantic and lexical branches."""

    semantic_rank: int | None = None
    semantic_score: float | None = None
    lexical_rank: int | None = None
    lexical_score: float | None = None
    contributing_branches: list[str] = Field(default_factory=list)


class RetrievedChunkResponse(BaseModel):
    """Source-grounded retrieved chunk with timestamps and course/lecture metadata."""

    chunk_id: UUID
    chunk_key: str
    source_id: UUID
    course_id: UUID | None = None
    course_name: str | None = None
    lecture_id: UUID
    lecture_title: str
    transcript_text: str
    start_time: float
    end_time: float
    start_char_offset: int
    end_char_offset: int
    sequence_number: int
    segment_ids: list[str]
    language: str
    score: float
    retrieval_method: str
    source_type: str | None = None
    document_filename: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    diagnostics: RetrievalItemDiagnostics


class RetrievalDiagnosticsResponse(BaseModel):
    """Query-level timing and candidate diagnostics."""

    query_ms: float
    lexical_ms: float
    semantic_ms: float
    fusion_ms: float
    total_ms: float
    lexical_candidates: int
    semantic_candidates: int
    scanned_vectors: int
    skipped_invalid_vectors: int
    rrf_k: int
    provider: str | None = None
    model: str | None = None
    warnings: list[str] = Field(default_factory=list)
    query_types: list[str] = Field(default_factory=list)
    query_variants: list[str] = Field(default_factory=list)
    decomposed_subqueries: list[str] = Field(default_factory=list)
    rrf_candidates: int = 0
    reranking_enabled: bool = False
    reranking_applied: bool = False
    rerank_ms: float = 0.0
    diversity_filtered: int = 0


class RAGRetrieveResponse(BaseModel):
    """Structured hybrid retrieval response (evidence only, no generated answers)."""

    query: str
    normalized_query: str
    detected_language: str
    mode: Literal["hybrid", "semantic", "lexical"]
    total_results: int
    results: list[RetrievedChunkResponse]
    diagnostics: RetrievalDiagnosticsResponse


class RAGAskRequest(BaseModel):
    """Authenticated grounded Q&A request across owned courses/lectures."""

    query: str = Field(..., min_length=1, max_length=4000)
    mode: Literal["hybrid", "semantic", "lexical"] = "hybrid"
    top_k: int = Field(default=8, ge=1, le=20)
    course_ids: list[UUID] = Field(default_factory=list, max_length=50)
    source_ids: list[UUID] = Field(default_factory=list, max_length=50)
    lecture_ids: list[UUID] = Field(default_factory=list, max_length=100)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=120)
    allow_external_transmission: bool = False
    min_retrieval_score: float | None = Field(default=None, ge=0.0, le=1.0)
    enable_query_intelligence: bool | None = None
    enable_expansion: bool | None = None
    enable_decomposition: bool | None = None
    enable_reranking: bool | None = None


class RAGCitationResponse(BaseModel):
    """Verified source citation bound to a retrieved transcript chunk."""

    citation_id: str
    chunk_id: UUID
    chunk_key: str
    source_id: UUID
    course_id: UUID | None = None
    course_name: str | None = None
    lecture_id: UUID
    lecture_title: str
    timestamp_label: str
    start_time: float
    end_time: float
    start_char_offset: int
    end_char_offset: int
    transcript_text: str


class RAGGroundedClaimResponse(BaseModel):
    """Single lecture-grounded claim with verified citation IDs."""

    statement: str
    citation_ids: list[str] = Field(default_factory=list)


class RAGContextBudgetDiagnostics(BaseModel):
    """Token budgeting and evidence selection diagnostics."""

    selected_chunks: int
    excluded_chunks: int
    context_tokens_used: int
    context_token_budget: int
    reserved_output_tokens: int


class RAGAskResponse(BaseModel):
    """Structured grounded answer separating lecture claims from explanations."""

    query: str
    normalized_query: str
    detected_language: str
    answer_text: str
    grounded_claims: list[RAGGroundedClaimResponse]
    explanatory_notes: str
    citations: list[RAGCitationResponse]
    insufficient_evidence: bool
    missing_information: str | None = None
    conflicting_evidence_notes: str | None = None
    verification_status: str
    invalid_citations_removed: list[str] = Field(default_factory=list)
    provider: str
    model: str
    is_external_provider: bool
    generation_ms: float
    context_diagnostics: RAGContextBudgetDiagnostics
    retrieval_diagnostics: RetrievalDiagnosticsResponse


class RAGConversationCreateRequest(BaseModel):
    """Create a persistent multi-turn academic conversation."""

    title: str = Field(default="New Conversation", min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    course_ids: list[UUID] = Field(default_factory=list, max_length=50)
    lecture_ids: list[UUID] = Field(default_factory=list, max_length=100)


class RAGConversationUpdateRequest(BaseModel):
    """Rename, archive/unarchive, or update course/lecture scope."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=500)
    status: Literal["active", "archived"] | None = None
    course_ids: list[UUID] | None = Field(default=None, max_length=50)
    lecture_ids: list[UUID] | None = Field(default=None, max_length=100)


class RAGConversationSummaryResponse(BaseModel):
    """Summary item for paginated conversation listing."""

    id: UUID
    title: str
    description: str | None = None
    status: str
    archived_at: datetime | None = None
    course_ids: list[UUID] = Field(default_factory=list)
    lecture_ids: list[UUID] = Field(default_factory=list)
    summary_text: str | None = None
    created_at: datetime
    updated_at: datetime


class RAGConversationListResponse(BaseModel):
    """Paginated list of user-owned conversations."""

    items: list[RAGConversationSummaryResponse]
    total: int
    limit: int
    offset: int


class RAGPersistedCitationResponse(BaseModel):
    """Persisted citation with live source availability flag."""

    id: UUID
    citation_id: str
    citation_origin: str
    source_id: UUID | None = None
    source_available: bool = True
    chunk_id: UUID | None = None
    chunk_key: str
    course_id: UUID | None = None
    course_name: str | None = None
    lecture_id: UUID | None = None
    lecture_title: str
    timestamp_label: str
    start_time: float
    end_time: float
    start_char_offset: int
    end_char_offset: int
    transcript_excerpt: str


class RAGConversationMessageResponse(BaseModel):
    """Single persisted student or assistant message."""

    id: UUID
    conversation_id: UUID
    sequence_number: int
    role: str
    content: str
    grounded_claims: list[RAGGroundedClaimResponse] = Field(default_factory=list)
    explanatory_notes: str = ""
    insufficient_evidence: bool = False
    missing_information: str | None = None
    verification_status: str = "verified"
    status: str = "completed"
    provider: str | None = None
    model: str | None = None
    is_external_provider: bool = False
    citations: list[RAGPersistedCitationResponse] = Field(default_factory=list)
    created_at: datetime


class RAGConversationDetailResponse(BaseModel):
    """Conversation metadata plus paginated messages."""

    conversation: RAGConversationSummaryResponse
    messages: list[RAGConversationMessageResponse]
    total_messages: int


class RAGConversationMessageCreateRequest(BaseModel):
    """Send a new question or follow-up inside a conversation."""

    query: str = Field(..., min_length=1, max_length=4000)
    mode: Literal["hybrid", "semantic", "lexical"] = "hybrid"
    top_k: int = Field(default=8, ge=1, le=20)
    course_ids: list[UUID] | None = Field(default=None, max_length=50)
    lecture_ids: list[UUID] | None = Field(default=None, max_length=100)
    provider: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=120)
    allow_external_transmission: bool = False


class RAGConversationTurnResponse(BaseModel):
    """Result of sending one multi-turn message."""

    conversation: RAGConversationSummaryResponse
    user_message: RAGConversationMessageResponse
    assistant_message: RAGConversationMessageResponse
    standalone_query: str
    depends_on_history: bool
    needs_clarification: bool
    history_tokens_used: int
    context_tokens_used: int

"""Phase RAG-1 & RAG-2 knowledge ingestion, indexing, and hybrid retrieval package."""

from app.rag.chunking import (
    DEFAULT_RAG_CHUNKING_CONFIG,
    RAGChunk,
    RAGChunkingConfig,
    build_rag_chunks,
    compute_transcript_sha256,
    count_rag_tokens,
)
from app.rag.context import AssembledContext, ContextAssemblyConfig, ContextAssemblyService
from app.rag.fusion import FusedCandidate, reciprocal_rank_fusion
from app.rag.generator import GeneratedRAGAnswer, RAGAnswerGenerator, validate_rag_provider_consent
from app.rag.indexer import RAGIndexService, ensure_rag_fts_schema
from app.rag.query import ProcessedQuery, process_retrieval_query
from app.rag.retriever import RAGRetrievalService, RetrievalOutput, RetrievedEvidenceItem

__all__ = [
    "AssembledContext",
    "ContextAssemblyConfig",
    "ContextAssemblyService",
    "DEFAULT_RAG_CHUNKING_CONFIG",
    "FusedCandidate",
    "GeneratedRAGAnswer",
    "ProcessedQuery",
    "RAGAnswerGenerator",
    "RAGChunk",
    "RAGChunkingConfig",
    "RAGIndexService",
    "RAGRetrievalService",
    "RetrievalOutput",
    "RetrievedEvidenceItem",
    "build_rag_chunks",
    "compute_transcript_sha256",
    "count_rag_tokens",
    "ensure_rag_fts_schema",
    "process_retrieval_query",
    "reciprocal_rank_fusion",
    "validate_rag_provider_consent",
]

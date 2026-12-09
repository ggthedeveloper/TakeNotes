# Lecture Understanding Engine (Phase 3)

## Purpose

The Lecture Understanding Engine transforms Phase 2 timestamped lecture transcripts into structured, teaching-sequence-preserving educational knowledge ready for Phase 4 notes generation.

## Six-Pass Processing Pipeline (`app/understanding/pipeline.py`)

1. **PASS 1 — Transcript Analysis**: Identifies subject, main topic, overview, learning objectives, and conclusion from preprocessed paragraphs.
2. **PASS 2 — Topic Segmentation**: Extracts ordered topic boundaries (`Topic`) with start/end timestamps and segment IDs.
3. **PASS 3 — Detailed Concept Extraction**: Processes token-bounded chunks concurrently (bounded by `ANALYSIS_MAX_CONCURRENCY`) to extract concepts, definitions, professor examples, LaTeX equations, comparisons, and important points with segment citations. Intermediate chunk outputs are cached (`MetadataCache`) and persisted in `analysis_chunks`.
4. **PASS 4 — Cross-Chunk Reconciliation**: Merges concepts spanning chunk overlaps while preserving first-appearance teaching order and deduplicating segment references.
5. **PASS 5 — Structured Output Generation**: Builds the chronological `teaching_sequence` timeline and assembles `LectureUnderstanding`.
6. **PASS 6 — Quality Validation (`app/understanding/validator.py`)**: Audits every `SourceReference` against real transcript segments, flags unsupported/uncertain items, and computes `transcript_coverage`.

## Language Support

Supports **English (`en`)**, **Hindi (`hi`)**, and **Hinglish (`hinglish`)** output while instructing LLMs to retain original scientific and mathematical terminology alongside translated explanations.

## Playlist-Level Synthesis (`app/understanding/playlist_analyzer.py`)

Processes lectures individually first, then aggregates completed `LectureAnalysis` records in original `playlist_position` order to produce:
- Ordered `lecture_summaries` and `combined_topic_sequence`
- `repeated_concepts` appearing across multiple lectures
- Evidence-grounded `cross_lecture_relationships` and `prerequisite_graph`

## Limitations

- Automated tests validate the full 6-pass pipeline using deterministic `MockLLMProvider`; real external LLM verification requires valid provider credentials (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENROUTER_API_KEY`) or a running `OLLAMA_BASE_URL` server.
- Token estimates use a deterministic character/word heuristic rather than vendor-specific tokenizers; exact billing cost is never fabricated without live provider usage metadata.

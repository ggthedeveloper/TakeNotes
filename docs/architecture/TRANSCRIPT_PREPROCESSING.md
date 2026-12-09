# Transcript Preprocessing & Intelligent Chunking

## Preprocessing (`app/understanding/preprocessor.py`)

`preprocess_transcript_segments()` normalizes Phase 2 `TranscriptSegment` rows without stripping equations, numbers, or meaningful lecturer explanations:

- Cleans redundant whitespace and removes empty segments.
- Removes only exact adjacent duplicate captions (common in overlapping VTT/SRT tracks).
- Validates non-negative monotonic timestamps (`end_time >= start_time`).
- Preserves speaker prefixes (`Professor:`, `Speaker 1:`) when present.
- Detects language hints (`en`, `hi` for Devanagari script, `hinglish` for mixed Hindi/English).
- Groups segments into coherent paragraphs while maintaining `segment_map[segment_id]`.

## Token-Aware Chunking (`app/understanding/chunker.py`)

`chunk_transcript()` splits preprocessed segments into bounded `TranscriptChunk`s configured via:
- `ANALYSIS_MAX_CHUNK_TOKENS` (default `1800`)
- `ANALYSIS_CHUNK_OVERLAP_TOKENS` (default `200`)

Each chunk records `chunk_id`, `lecture_id`, `sequence_number`, `start_time`, `end_time`, `segment_ids`, `primary_segment_ids`, `overlap_segment_ids`, and `estimated_tokens`. Sentence completions, time pauses (`>= 3.0s`), and equation derivation continuations are checked to avoid splitting formulas mid-derivation.

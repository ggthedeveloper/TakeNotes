# Transcript Acquisition Engine

## Modular Interface (`BaseTranscriptSource`)

Located in `backend/app/transcripts/interfaces.py`:

- `get_transcript(video_id, language)` -> `TranscriptContract`
- `get_availability(video_id)` -> `TranscriptAvailability`
- `get_supported_languages(video_id)` -> `list[str]`

Every transcript record stores `language`, `original_language`, `source_method`, `full_text`, `status`, `failure_reason`, and ordered `TranscriptSegment` rows (`sequence_number`, `start_time`, `end_time`, `text`).

## Acquisition Methods

1. **Permitted YouTube Captions (`OfficialYouTubeCaptionSource`)**:
   - Inspects caption tracks via official YouTube Data API v3 `captions.list`.
   - Does **not** scrape `youtube.com` pages or use unofficial downloaders.
   - Because YouTube Data API v3 `captions.download` requires video-owner OAuth authorization, non-owned videos return `status="unavailable"` with a clear explanation directing users to upload `.srt`/`.vtt` subtitles or authorized audio.
2. **Subtitle File Uploads (`.srt` / `.vtt`)**:
   - Parsed by `app/transcripts/subtitle_parser.py` (`parse_srt`, `parse_vtt`).
   - Validates UTF-8 encoding, cue structure, non-negative monotonic cue bounds (`end_time >= start_time`), strips HTML/cue markup safely, and exports to `TXT`, `SRT`, or `VTT`.
3. **Authorized Audio Transcription (`OpenAIWhisperProvider` / `LocalWhisperProvider`)**:
   - Extends `BaseTranscriptionProvider` (`app/providers/interfaces/base.py`).
   - `OpenAIWhisperProvider` calls `/v1/audio/transcriptions` (`whisper-1`, `verbose_json` segment timestamps) when `OPENAI_API_KEY` is configured.
   - `LocalWhisperProvider` uses `faster-whisper` when installed locally, or raises `ProviderUnavailableError` cleanly if absent.
   - Outside automated tests, `TRANSCRIPTION_PROVIDER=mock` refuses to fabricate transcripts for uploaded audio.

## Testing

```bash
cd backend
.venv/bin/pytest tests/test_transcripts.py -v
```

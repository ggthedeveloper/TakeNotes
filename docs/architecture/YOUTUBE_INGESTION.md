# YouTube Ingestion & Metadata Extraction

## Overview

Phase 2 integrates the official **YouTube Data API v3** (`Playlists.list`, `PlaylistItems.list`, and batched `Videos.list`) for validating, previewing, and persisting individual YouTube videos and ordered course playlists.

## Supported URL Formats

Only official YouTube hostnames (`youtube.com`, `www.youtube.com`, `m.youtube.com`, `music.youtube.com`, `youtu.be`, `www.youtu.be`) over `http`/`https` without embedded credentials are accepted:

- Individual video: `https://www.youtube.com/watch?v=VIDEO_ID`
- Short link: `https://youtu.be/VIDEO_ID`
- Shorts / Live / Embed: `https://www.youtube.com/shorts/VIDEO_ID`, `https://www.youtube.com/live/VIDEO_ID`
- Playlist: `https://www.youtube.com/playlist?list=PLAYLIST_ID`
- Video inside playlist: `https://www.youtube.com/watch?v=VIDEO_ID&list=PLAYLIST_ID` (users may choose to ingest the full playlist or the single video)

Video IDs must match `^[A-Za-z0-9_-]{11}$` and playlist IDs must match `^[A-Za-z0-9_-]{10,64}$`. Non-YouTube domains, IP addresses, `localhost`, and `file://` URLs are rejected to prevent SSRF.

## Environment Configuration

Set server-side in `.env` (never exposed to the frontend):

- `YOUTUBE_API_KEY`: YouTube Data API v3 key
- `YOUTUBE_API_BASE_URL`: Defaults to `https://www.googleapis.com/youtube/v3`
- `YOUTUBE_CACHE_TTL_SECONDS`: TTL for video/playlist metadata cache (default `300`)
- `INGESTION_RATE_LIMIT_REQUESTS` / `INGESTION_RATE_LIMIT_WINDOW_SECONDS`: Rate limits for ingestion routes

## Playlist Pagination, Ordering & Deduplication

- `YouTubeClient.get_playlist()` follows `nextPageToken` across all pages (`maxResults=50`), sorts entries by `snippet.position`, deduplicates video IDs, and fetches full video metadata in 50-item batches via `Videos.list`.
- Private, deleted, or unavailable videos are marked with `availability_status` (`private`, `deleted`, `unavailable`) rather than failing the entire playlist.
- Duplicate source submissions for the same user/project return `409 Conflict` with `details.existing_source_id`.
- `lectures` enforces `UniqueConstraint("source_id", "youtube_video_id")`.

## Testing

```bash
cd backend
.venv/bin/pytest tests/test_youtube_url.py tests/test_youtube_client.py tests/test_ingestion_api.py -v
```

Automated tests use `httpx.MockTransport` for deterministic offline execution. Live YouTube Data API v3 calls require a valid `YOUTUBE_API_KEY`.

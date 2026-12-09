"""Strict YouTube URL parser, validator, normalizer, and SSRF guard."""

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import parse_qs, urlparse

from app.core.exceptions import BadRequestError

_ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
}

_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_PLAYLIST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{10,64}$")


@dataclass(frozen=True)
class ParsedYouTubeURL:
    """Normalized representation of a validated YouTube URL."""

    detected_type: Literal["video", "playlist", "video_and_playlist"]
    video_id: str | None
    playlist_id: str | None
    canonical_url: str
    original_url: str


def validate_video_id(video_id: str) -> str:
    """Validate strict YouTube 11-character video ID format."""
    cleaned = video_id.strip()
    if not _VIDEO_ID_RE.match(cleaned):
        raise BadRequestError("Invalid YouTube video identifier.")
    return cleaned


def validate_playlist_id(playlist_id: str) -> str:
    """Validate strict YouTube playlist ID format."""
    cleaned = playlist_id.strip()
    if not _PLAYLIST_ID_RE.match(cleaned):
        raise BadRequestError("Invalid YouTube playlist identifier.")
    return cleaned


def parse_youtube_url(raw_url: str) -> ParsedYouTubeURL:
    """Validate and normalize a YouTube video or playlist URL.

    Rejects non-YouTube domains, embedded credentials, IP hosts, and malformed IDs.
    """
    original = raw_url.strip()
    if not original:
        raise BadRequestError("YouTube URL is required.")
    if len(original) > 1024:
        raise BadRequestError("YouTube URL is too long.")

    parsed = urlparse(original)
    if parsed.scheme.lower() not in {"http", "https"}:
        raise BadRequestError("Only HTTP/HTTPS YouTube URLs are supported.")
    if parsed.username or parsed.password:
        raise BadRequestError("URLs containing embedded credentials are not allowed.")

    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_YOUTUBE_HOSTS:
        raise BadRequestError(
            "Unsupported domain. Please submit a valid youtube.com or youtu.be URL."
        )

    query = parse_qs(parsed.query)
    path_parts = [part for part in parsed.path.split("/") if part]

    video_id: str | None = None
    playlist_id: str | None = None

    if "list" in query and query["list"]:
        playlist_id = validate_playlist_id(query["list"][0])

    if host in {"youtu.be", "www.youtu.be"}:
        if len(path_parts) != 1:
            raise BadRequestError("Malformed youtu.be video URL.")
        video_id = validate_video_id(path_parts[0])
    else:
        if parsed.path in {"/watch", "/watch/"}:
            if "v" in query and query["v"]:
                video_id = validate_video_id(query["v"][0])
        elif parsed.path in {"/playlist", "/playlist/"}:
            if playlist_id is None:
                raise BadRequestError("Playlist URL must include a valid 'list' query parameter.")
        elif len(path_parts) >= 2 and path_parts[0] in {"shorts", "live", "embed"}:
            video_id = validate_video_id(path_parts[1])
        else:
            raise BadRequestError(
                "Unsupported YouTube URL format. "
                "Use /watch?v=..., /playlist?list=..., or youtu.be/..."
            )

    if video_id and playlist_id:
        detected_type: Literal["video", "playlist", "video_and_playlist"] = "video_and_playlist"
        canonical_url = f"https://www.youtube.com/watch?v={video_id}&list={playlist_id}"
    elif playlist_id:
        detected_type = "playlist"
        canonical_url = f"https://www.youtube.com/playlist?list={playlist_id}"
    elif video_id:
        detected_type = "video"
        canonical_url = f"https://www.youtube.com/watch?v={video_id}"
    else:
        raise BadRequestError("Could not extract a YouTube video or playlist ID from the URL.")

    return ParsedYouTubeURL(
        detected_type=detected_type,
        video_id=video_id,
        playlist_id=playlist_id,
        canonical_url=canonical_url,
        original_url=original,
    )

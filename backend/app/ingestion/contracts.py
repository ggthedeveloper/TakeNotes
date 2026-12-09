"""Typed contracts for YouTube metadata extraction."""

from datetime import datetime

from pydantic import BaseModel, Field


class YouTubeVideoMetadata(BaseModel):
    """Metadata for a single YouTube lecture video."""

    youtube_video_id: str
    title: str
    description: str | None = None
    channel_name: str | None = None
    channel_id: str | None = None
    thumbnail_url: str | None = None
    duration_seconds: int | None = None
    published_at: datetime | None = None
    original_url: str
    playlist_position: int = 0
    availability_status: str = "available"


class YouTubePlaylistMetadata(BaseModel):
    """Metadata and ordered video list for a YouTube playlist."""

    youtube_playlist_id: str
    title: str
    description: str | None = None
    channel_name: str | None = None
    channel_id: str | None = None
    thumbnail_url: str | None = None
    total_videos: int
    videos: list[YouTubeVideoMetadata] = Field(default_factory=list)

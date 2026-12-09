"""YouTube ingestion package: URL parsing, metadata caching, and Data API v3 client."""

from app.ingestion.cache import MetadataCache, get_metadata_cache
from app.ingestion.contracts import YouTubePlaylistMetadata, YouTubeVideoMetadata
from app.ingestion.youtube_client import (
    YouTubeAPIError,
    YouTubeClient,
    YouTubeConfigurationError,
    YouTubeQuotaError,
    YouTubeUnavailableError,
)
from app.ingestion.youtube_url import ParsedYouTubeURL, parse_youtube_url

__all__ = [
    "MetadataCache",
    "get_metadata_cache",
    "ParsedYouTubeURL",
    "parse_youtube_url",
    "YouTubeAPIError",
    "YouTubeClient",
    "YouTubeConfigurationError",
    "YouTubeQuotaError",
    "YouTubeUnavailableError",
    "YouTubePlaylistMetadata",
    "YouTubeVideoMetadata",
]

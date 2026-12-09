"""Official YouTube Data API v3 client for video and playlist metadata."""

import re
from datetime import datetime
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.core.exceptions import AppException
from app.ingestion.cache import MetadataCache, get_metadata_cache
from app.ingestion.contracts import YouTubePlaylistMetadata, YouTubeVideoMetadata

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


class YouTubeAPIError(AppException):
    status_code = 502
    code = "youtube_api_error"


class YouTubeConfigurationError(YouTubeAPIError):
    status_code = 503
    code = "youtube_not_configured"


class YouTubeQuotaError(YouTubeAPIError):
    status_code = 429
    code = "youtube_quota_exceeded"


class YouTubeUnavailableError(YouTubeAPIError):
    status_code = 404
    code = "youtube_resource_unavailable"


def parse_iso8601_duration(duration_str: str | None) -> int | None:
    """Convert an ISO 8601 duration (e.g., PT1H12M5S) into total seconds."""
    if not duration_str:
        return None
    match = _ISO_DURATION_RE.match(duration_str.strip())
    if not match:
        return None
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def _pick_best_thumbnail(thumbnails: dict[str, Any] | None) -> str | None:
    if not thumbnails:
        return None
    for key in ("maxres", "standard", "high", "medium", "default"):
        item = thumbnails.get(key)
        if isinstance(item, dict) and item.get("url"):
            return str(item["url"])
    return None


def _parse_published_at(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class YouTubeClient:
    """Client for YouTube Data API v3 using official Videos.list and PlaylistItems.list."""

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        cache: MetadataCache | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._cache = cache or get_metadata_cache()
        self._transport = transport

    def _require_api_key(self) -> str:
        secret = self._settings.YOUTUBE_API_KEY
        if secret is None or not secret.get_secret_value().strip():
            raise YouTubeConfigurationError(
                "YouTube Data API v3 is not configured on the server (missing YOUTUBE_API_KEY)."
            )
        return secret.get_secret_value().strip()

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        api_key = self._require_api_key()
        base_url = self._settings.YOUTUBE_API_BASE_URL.rstrip("/")
        request_params = {**params, "key": api_key}

        try:
            async with httpx.AsyncClient(
                timeout=15.0,
                transport=self._transport,
            ) as client:
                response = await client.get(f"{base_url}/{path.lstrip('/')}", params=request_params)
        except httpx.TimeoutException as exc:
            raise YouTubeAPIError("YouTube API request timed out.") from exc
        except httpx.HTTPError as exc:
            raise YouTubeAPIError("Failed to communicate with YouTube API.") from exc

        if response.status_code == 200:
            return response.json()

        error_reason = ""
        try:
            payload = response.json()
            errors = payload.get("error", {}).get("errors", [])
            if errors and isinstance(errors, list):
                error_reason = str(errors[0].get("reason", ""))
        except Exception:
            error_reason = ""

        if response.status_code in {403, 429} and error_reason in {
            "quotaExceeded",
            "dailyLimitExceeded",
            "rateLimitExceeded",
        }:
            raise YouTubeQuotaError("YouTube Data API quota exceeded. Please try again later.")
        if response.status_code == 404:
            raise YouTubeUnavailableError("Requested YouTube resource was not found.")
        if response.status_code in {400, 403}:
            raise YouTubeAPIError(
                f"YouTube API rejected the request ({error_reason or response.status_code})."
            )
        raise YouTubeAPIError(f"YouTube API returned status {response.status_code}.")

    async def get_videos_batch(
        self,
        video_ids: list[str],
    ) -> dict[str, YouTubeVideoMetadata]:
        """Fetch metadata for up to N video IDs using batched Videos.list calls."""
        results: dict[str, YouTubeVideoMetadata] = {}
        missing_ids: list[str] = []

        for vid in video_ids:
            cached = self._cache.get_json(f"video:{vid}")
            if cached is not None:
                results[vid] = YouTubeVideoMetadata.model_validate(cached)
            else:
                missing_ids.append(vid)

        for i in range(0, len(missing_ids), 50):
            batch = missing_ids[i : i + 50]
            data = await self._get(
                "videos",
                {
                    "part": "snippet,contentDetails,status",
                    "id": ",".join(batch),
                    "maxResults": 50,
                },
            )
            for item in data.get("items", []):
                vid = str(item.get("id", ""))
                snippet = item.get("snippet", {})
                content_details = item.get("contentDetails", {})
                status_obj = item.get("status", {})

                privacy = str(status_obj.get("privacyStatus", "public"))
                upload_status = str(status_obj.get("uploadStatus", "processed"))
                if privacy == "private":
                    availability = "private"
                elif upload_status in {"deleted", "rejected"}:
                    availability = "deleted"
                elif upload_status == "failed":
                    availability = "unavailable"
                else:
                    availability = "available"

                meta = YouTubeVideoMetadata(
                    youtube_video_id=vid,
                    title=str(snippet.get("title") or f"Video {vid}"),
                    description=snippet.get("description"),
                    channel_name=snippet.get("channelTitle"),
                    channel_id=snippet.get("channelId"),
                    thumbnail_url=_pick_best_thumbnail(snippet.get("thumbnails")),
                    duration_seconds=parse_iso8601_duration(content_details.get("duration")),
                    published_at=_parse_published_at(snippet.get("publishedAt")),
                    original_url=f"https://www.youtube.com/watch?v={vid}",
                    availability_status=availability,
                )
                results[vid] = meta
                self._cache.set_json(f"video:{vid}", meta.model_dump(mode="json"))

        return results

    async def get_video(self, video_id: str) -> YouTubeVideoMetadata:
        """Fetch metadata for a single video or raise YouTubeUnavailableError if absent."""
        batch = await self.get_videos_batch([video_id])
        meta = batch.get(video_id)
        if meta is None:
            raise YouTubeUnavailableError(
                f"YouTube video '{video_id}' is unavailable, private, or deleted."
            )
        return meta

    async def get_playlist(self, playlist_id: str) -> YouTubePlaylistMetadata:
        """Fetch playlist metadata and all ordered items across paginated responses."""
        cached = self._cache.get_json(f"playlist:{playlist_id}")
        if cached is not None:
            return YouTubePlaylistMetadata.model_validate(cached)

        pl_resp = await self._get(
            "playlists",
            {
                "part": "snippet,contentDetails",
                "id": playlist_id,
                "maxResults": 1,
            },
        )
        pl_items = pl_resp.get("items", [])
        if not pl_items:
            raise YouTubeUnavailableError(
                f"YouTube playlist '{playlist_id}' was not found or is private."
            )
        pl_obj = pl_items[0]
        pl_snippet = pl_obj.get("snippet", {})

        ordered_entries: list[tuple[int, str, str, str | None]] = []
        next_page_token: str | None = None

        while True:
            params: dict[str, Any] = {
                "part": "snippet,contentDetails,status",
                "playlistId": playlist_id,
                "maxResults": 50,
            }
            if next_page_token:
                params["pageToken"] = next_page_token

            page = await self._get("playlistItems", params)
            for item in page.get("items", []):
                snippet = item.get("snippet", {})
                content_details = item.get("contentDetails", {})
                resource_id = snippet.get("resourceId", {})
                vid = str(
                    content_details.get("videoId") or resource_id.get("videoId") or ""
                ).strip()
                if not vid:
                    continue
                position = int(snippet.get("position", len(ordered_entries)))
                title = str(snippet.get("title") or f"Video {vid}")
                privacy = str(item.get("status", {}).get("privacyStatus", ""))
                ordered_entries.append((position, vid, title, privacy))

            next_page_token = page.get("nextPageToken")
            if not next_page_token:
                break

        ordered_entries.sort(key=lambda entry: entry[0])
        unique_video_ids = list(dict.fromkeys(entry[1] for entry in ordered_entries))
        videos_map = (
            await self.get_videos_batch(unique_video_ids) if unique_video_ids else {}
        )

        ordered_videos: list[YouTubeVideoMetadata] = []
        seen_ids: set[str] = set()
        for position, vid, fallback_title, item_privacy in ordered_entries:
            if vid in seen_ids:
                continue
            seen_ids.add(vid)
            video_meta = videos_map.get(vid)
            if video_meta is not None:
                ordered_videos.append(
                    video_meta.model_copy(update={"playlist_position": position})
                )
            else:
                lowered = fallback_title.lower()
                if "private" in lowered or item_privacy == "private":
                    availability = "private"
                elif "deleted" in lowered:
                    availability = "deleted"
                else:
                    availability = "unavailable"
                ordered_videos.append(
                    YouTubeVideoMetadata(
                        youtube_video_id=vid,
                        title=fallback_title,
                        original_url=f"https://www.youtube.com/watch?v={vid}",
                        playlist_position=position,
                        availability_status=availability,
                    )
                )

        accessible_count = sum(
            1 for v in ordered_videos if v.availability_status == "available"
        )
        playlist_meta = YouTubePlaylistMetadata(
            youtube_playlist_id=playlist_id,
            title=str(pl_snippet.get("title") or f"Playlist {playlist_id}"),
            description=pl_snippet.get("description"),
            channel_name=pl_snippet.get("channelTitle"),
            channel_id=pl_snippet.get("channelId"),
            thumbnail_url=_pick_best_thumbnail(pl_snippet.get("thumbnails")),
            total_videos=accessible_count,
            videos=ordered_videos,
        )
        self._cache.set_json(f"playlist:{playlist_id}", playlist_meta.model_dump(mode="json"))
        return playlist_meta

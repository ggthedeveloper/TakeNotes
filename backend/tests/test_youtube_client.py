"""Tests for official YouTube Data API v3 client using mocked HTTPX transport."""

import httpx
import pytest

from app.core.config import Settings
from app.ingestion.cache import MetadataCache
from app.ingestion.youtube_client import (
    YouTubeClient,
    YouTubeConfigurationError,
    YouTubeQuotaError,
    YouTubeUnavailableError,
    parse_iso8601_duration,
)


def test_parse_iso8601_duration() -> None:
    assert parse_iso8601_duration("PT45S") == 45
    assert parse_iso8601_duration("PT12M30S") == 750
    assert parse_iso8601_duration("PT1H2M3S") == 3723
    assert parse_iso8601_duration("P1DT1H") == 90000
    assert parse_iso8601_duration(None) is None


@pytest.mark.asyncio
async def test_youtube_client_video_and_cache() -> None:
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        assert request.url.path.endswith("/videos")
        return httpx.Response(
            200,
            json={
                "items": [
                    {
                        "id": "vid12345678",
                        "snippet": {
                            "title": "Lecture 1: Vector Spaces",
                            "description": "Intro to linear algebra",
                            "channelTitle": "MIT OpenCourseWare",
                            "channelId": "UC_MIT",
                            "publishedAt": "2020-01-15T10:00:00Z",
                            "thumbnails": {"high": {"url": "https://i.ytimg.com/vi/vid/hq.jpg"}},
                        },
                        "contentDetails": {"duration": "PT48M10S"},
                        "status": {"privacyStatus": "public", "uploadStatus": "processed"},
                    }
                ]
            },
        )

    settings = Settings(APP_ENV="test", YOUTUBE_API_KEY="AIzaTestKey1234567890")
    cache = MetadataCache(settings)
    client = YouTubeClient(
        settings,
        cache=cache,
        transport=httpx.MockTransport(handler),
    )

    first = await client.get_video("vid12345678")
    second = await client.get_video("vid12345678")
    assert first.title == "Lecture 1: Vector Spaces"
    assert first.duration_seconds == 2890
    assert second.title == first.title
    assert call_count == 1  # Second call served from cache


@pytest.mark.asyncio
async def test_youtube_client_playlist_pagination_and_unavailable_items() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/playlists"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "PL_TEST_123456",
                            "snippet": {
                                "title": "Linear Algebra Course",
                                "description": "Full semester",
                                "channelTitle": "MIT OCW",
                                "channelId": "UC_MIT",
                            },
                        }
                    ]
                },
            )
        if path.endswith("/playlistItems"):
            page_token = request.url.params.get("pageToken")
            if not page_token:
                return httpx.Response(
                    200,
                    json={
                        "nextPageToken": "PAGE_2",
                        "items": [
                            {
                                "snippet": {
                                    "position": 1,
                                    "title": "Lecture 2",
                                    "resourceId": {"videoId": "vid22222222"},
                                },
                                "contentDetails": {"videoId": "vid22222222"},
                                "status": {"privacyStatus": "public"},
                            },
                            {
                                "snippet": {
                                    "position": 0,
                                    "title": "Lecture 1",
                                    "resourceId": {"videoId": "vid11111111"},
                                },
                                "contentDetails": {"videoId": "vid11111111"},
                                "status": {"privacyStatus": "public"},
                            },
                        ],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "snippet": {
                                "position": 2,
                                "title": "Private video",
                                "resourceId": {"videoId": "vid33333333"},
                            },
                            "contentDetails": {"videoId": "vid33333333"},
                            "status": {"privacyStatus": "private"},
                        }
                    ]
                },
            )
        if path.endswith("/videos"):
            return httpx.Response(
                200,
                json={
                    "items": [
                        {
                            "id": "vid11111111",
                            "snippet": {"title": "Lecture 1", "channelTitle": "MIT OCW"},
                            "contentDetails": {"duration": "PT30M"},
                            "status": {"privacyStatus": "public", "uploadStatus": "processed"},
                        },
                        {
                            "id": "vid22222222",
                            "snippet": {"title": "Lecture 2", "channelTitle": "MIT OCW"},
                            "contentDetails": {"duration": "PT40M"},
                            "status": {"privacyStatus": "public", "uploadStatus": "processed"},
                        },
                    ]
                },
            )
        raise AssertionError(f"Unexpected path: {path}")

    settings = Settings(APP_ENV="test", YOUTUBE_API_KEY="AIzaTestKey1234567890")
    client = YouTubeClient(
        settings,
        cache=MetadataCache(settings),
        transport=httpx.MockTransport(handler),
    )

    playlist = await client.get_playlist("PL_TEST_123456")
    assert playlist.title == "Linear Algebra Course"
    assert playlist.total_videos == 2
    assert [v.youtube_video_id for v in playlist.videos] == [
        "vid11111111",
        "vid22222222",
        "vid33333333",
    ]
    assert [v.playlist_position for v in playlist.videos] == [0, 1, 2]
    assert playlist.videos[2].availability_status == "private"


@pytest.mark.asyncio
async def test_youtube_client_missing_key_quota_and_unavailable() -> None:
    no_key_client = YouTubeClient(Settings(APP_ENV="test", YOUTUBE_API_KEY=None))
    with pytest.raises(YouTubeConfigurationError):
        await no_key_client.get_video("vid12345678")

    def quota_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            json={"error": {"errors": [{"reason": "quotaExceeded"}]}},
        )

    settings = Settings(APP_ENV="test", YOUTUBE_API_KEY="AIzaTestKey1234567890")
    quota_client = YouTubeClient(
        settings,
        cache=MetadataCache(settings),
        transport=httpx.MockTransport(quota_handler),
    )
    with pytest.raises(YouTubeQuotaError):
        await quota_client.get_video("vid12345678")

    def empty_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"items": []})

    missing_client = YouTubeClient(
        settings,
        cache=MetadataCache(settings),
        transport=httpx.MockTransport(empty_handler),
    )
    with pytest.raises(YouTubeUnavailableError):
        await missing_client.get_video("vid99999999")

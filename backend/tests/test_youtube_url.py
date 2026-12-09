"""Tests for YouTube URL parsing, normalization, and SSRF prevention."""

import pytest

from app.core.exceptions import BadRequestError
from app.ingestion.youtube_url import parse_youtube_url


def test_parse_individual_video_urls() -> None:
    p1 = parse_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert p1.detected_type == "video"
    assert p1.video_id == "dQw4w9WgXcQ"
    assert p1.playlist_id is None
    assert p1.canonical_url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

    p2 = parse_youtube_url("https://youtu.be/dQw4w9WgXcQ?t=42")
    assert p2.detected_type == "video"
    assert p2.video_id == "dQw4w9WgXcQ"

    p3 = parse_youtube_url("https://www.youtube.com/shorts/dQw4w9WgXcQ")
    assert p3.detected_type == "video"
    assert p3.video_id == "dQw4w9WgXcQ"


def test_parse_playlist_and_combined_urls() -> None:
    pl = parse_youtube_url("https://www.youtube.com/playlist?list=PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf")
    assert pl.detected_type == "playlist"
    assert pl.playlist_id == "PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf"
    assert pl.video_id is None

    combined = parse_youtube_url(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf"
    )
    assert combined.detected_type == "video_and_playlist"
    assert combined.video_id == "dQw4w9WgXcQ"
    assert combined.playlist_id == "PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "not-a-url",
        "file:///etc/passwd",
        "http://127.0.0.1:8000/watch?v=dQw4w9WgXcQ",
        "https://localhost/watch?v=dQw4w9WgXcQ",
        "https://evil.com/watch?v=dQw4w9WgXcQ",
        "https://user:pass@www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/watch?v=too_short",
        "https://www.youtube.com/playlist?list=bad",
        "https://youtu.be/dQw4w9WgXcQ/extra",
        "https://www.youtube.com/channel/UC123456",
    ],
)
def test_reject_invalid_or_ssrf_urls(bad_url: str) -> None:
    with pytest.raises(BadRequestError):
        parse_youtube_url(bad_url)

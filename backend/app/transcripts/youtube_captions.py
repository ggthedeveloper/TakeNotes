"""Official YouTube Data API v3 caption inspection source (no scraping or bypasses)."""

import httpx

from app.core.config import Settings, get_settings
from app.transcripts.contracts import TranscriptAvailability, TranscriptContract
from app.transcripts.interfaces import BaseTranscriptSource


class OfficialYouTubeCaptionSource(BaseTranscriptSource):
    """Checks permitted caption metadata using the official YouTube Data API v3 captions.list.

    Does not scrape youtube.com pages or bypass video-owner OAuth restrictions.
    """

    source_method = "youtube_captions"

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._transport = transport

    async def _list_caption_tracks(self, video_id: str) -> tuple[list[str], str | None]:
        secret = self._settings.YOUTUBE_API_KEY
        if secret is None or not secret.get_secret_value().strip():
            return [], "YouTube Data API v3 key is not configured on the server."

        api_key = secret.get_secret_value().strip()
        base_url = self._settings.YOUTUBE_API_BASE_URL.rstrip("/")
        try:
            async with httpx.AsyncClient(timeout=15.0, transport=self._transport) as client:
                resp = await client.get(
                    f"{base_url}/captions",
                    params={"part": "snippet", "videoId": video_id, "key": api_key},
                )
        except httpx.HTTPError:
            return [], "Could not reach YouTube Data API to inspect caption tracks."

        if resp.status_code != 200:
            return [], f"YouTube Captions API returned status {resp.status_code}."

        items = resp.json().get("items", [])
        languages: list[str] = []
        for item in items:
            lang = item.get("snippet", {}).get("language")
            if isinstance(lang, str) and lang and lang not in languages:
                languages.append(lang)
        if not languages:
            return [], "No caption tracks were reported by the official YouTube Captions API."
        return languages, None

    async def get_supported_languages(self, video_id: str) -> list[str]:
        languages, _ = await self._list_caption_tracks(video_id)
        return languages

    async def get_availability(self, video_id: str) -> TranscriptAvailability:
        languages, err = await self._list_caption_tracks(video_id)
        if err:
            return TranscriptAvailability(
                is_available=False,
                available_languages=[],
                source_method=self.source_method,
                reason=err,
            )
        return TranscriptAvailability(
            is_available=False,
            available_languages=languages,
            source_method=self.source_method,
            reason=(
                "Caption tracks exist, but YouTube Data API v3 caption downloads require "
                "video-owner OAuth authorization. Upload an SRT/VTT subtitle file or "
                "authorized audio instead."
            ),
        )

    async def get_transcript(
        self,
        video_id: str,
        language: str | None = None,
    ) -> TranscriptContract:
        availability = await self.get_availability(video_id)
        chosen_lang = language or (
            availability.available_languages[0] if availability.available_languages else "en"
        )
        return TranscriptContract(
            video_id=video_id,
            language=chosen_lang,
            original_language=(
                availability.available_languages[0] if availability.available_languages else None
            ),
            transcript_text="",
            segments=[],
            source_method=self.source_method,
            acquisition_status="unavailable",
            failure_reason=availability.reason
            or "Automatic caption download is not permitted without video-owner authorization.",
        )

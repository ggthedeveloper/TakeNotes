"""Abstract transcript source interface."""

from abc import ABC, abstractmethod

from app.transcripts.contracts import TranscriptAvailability, TranscriptContract


class BaseTranscriptSource(ABC):
    """Modular transcript acquisition contract."""

    source_method: str

    @abstractmethod
    async def get_transcript(
        self,
        video_id: str,
        language: str | None = None,
    ) -> TranscriptContract:
        """Retrieve a transcript and timestamped segments for a video."""

    @abstractmethod
    async def get_availability(self, video_id: str) -> TranscriptAvailability:
        """Check whether a transcript can be acquired via this source."""

    @abstractmethod
    async def get_supported_languages(self, video_id: str) -> list[str]:
        """Return available language codes detected for this video."""

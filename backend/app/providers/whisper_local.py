"""Local Whisper transcription adapter (active only when optional package is installed)."""

import asyncio
import importlib.util
from pathlib import Path

from app.providers.contracts import (
    TranscriptionRequest,
    TranscriptionResponse,
    TranscriptionSegment,
)
from app.providers.exceptions import ProviderResponseError, ProviderUnavailableError
from app.providers.interfaces.base import BaseTranscriptionProvider, RetryPolicy


class LocalWhisperProvider(BaseTranscriptionProvider):
    """Runs local Whisper inference when `faster-whisper` is installed."""

    provider_name = "local_whisper"

    def __init__(
        self,
        *,
        default_model: str = "base",
        retry_policy: RetryPolicy | None = None,
    ) -> None:
        super().__init__(default_model=default_model, retry_policy=retry_policy)

    @staticmethod
    def is_available() -> bool:
        return importlib.util.find_spec("faster_whisper") is not None

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResponse:
        model_name = self.resolve_model(request.model)
        if not self.is_available():
            raise ProviderUnavailableError(
                "Local Whisper dependency ('faster-whisper') is not installed on the server.",
                provider=self.provider_name,
                model=model_name,
            )

        audio_path = Path(request.audio_uri)
        if not audio_path.is_file():
            raise ProviderResponseError(
                "Audio file for local transcription was not found.",
                provider=self.provider_name,
                model=model_name,
            )

        def _run_local() -> TranscriptionResponse:
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]

            model = WhisperModel(model_name, device="cpu", compute_type="int8")
            lang_arg = (
                None if not request.language or request.language == "auto" else request.language
            )
            seg_iter, info = model.transcribe(str(audio_path), language=lang_arg)
            segments: list[TranscriptionSegment] = []
            text_parts: list[str] = []
            for seg in seg_iter:
                seg_text = str(seg.text).strip()
                if not seg_text:
                    continue
                text_parts.append(seg_text)
                segments.append(
                    TranscriptionSegment(
                        start_seconds=float(seg.start),
                        end_seconds=float(seg.end),
                        text=seg_text,
                    )
                )
            return TranscriptionResponse(
                provider=self.provider_name,
                model=model_name,
                text=" ".join(text_parts),
                language=str(getattr(info, "language", None) or request.language or "en"),
                segments=segments,
            )

        return await asyncio.to_thread(_run_local)

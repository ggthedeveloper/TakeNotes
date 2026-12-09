"""OpenAI Whisper-compatible transcription provider adapter."""

from pathlib import Path

import httpx
from pydantic import SecretStr

from app.providers.contracts import (
    TranscriptionRequest,
    TranscriptionResponse,
    TranscriptionSegment,
)
from app.providers.exceptions import (
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTransientError,
)
from app.providers.interfaces.base import (
    BaseTranscriptionProvider,
    RetryPolicy,
    execute_with_resilience,
)


class OpenAIWhisperProvider(BaseTranscriptionProvider):
    """Calls OpenAI /v1/audio/transcriptions (or compatible endpoint) with authorized audio."""

    provider_name = "openai_whisper"

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        default_model: str = "whisper-1",
        base_url: str = "https://api.openai.com/v1",
        retry_policy: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(default_model=default_model, retry_policy=retry_policy)
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    def _require_key(self) -> str:
        if self._api_key is None or not self._api_key.get_secret_value().strip():
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is required for OpenAI Whisper transcription.",
                provider=self.provider_name,
                model=self.default_model,
            )
        return self._api_key.get_secret_value().strip()

    async def transcribe(self, request: TranscriptionRequest) -> TranscriptionResponse:
        model = self.resolve_model(request.model)
        api_key = self._require_key()
        audio_path = Path(request.audio_uri)
        if not audio_path.is_file():
            raise ProviderResponseError(
                "Audio file for transcription could not be located on the server.",
                provider=self.provider_name,
                model=model,
            )

        async def _op() -> TranscriptionResponse:
            form_data: dict[str, str] = {
                "model": model,
                "response_format": "verbose_json",
                "timestamp_granularities[]": "segment",
            }
            if request.language and request.language != "auto":
                form_data["language"] = request.language

            audio_bytes = audio_path.read_bytes()
            files = {"file": (audio_path.name, audio_bytes, "application/octet-stream")}
            headers = {"Authorization": f"Bearer {api_key}"}

            try:
                async with httpx.AsyncClient(
                    timeout=self.retry_policy.timeout_seconds,
                    transport=self._transport,
                ) as client:
                    resp = await client.post(
                        f"{self._base_url}/audio/transcriptions",
                        headers=headers,
                        data=form_data,
                        files=files,
                    )
            except httpx.TimeoutException as exc:
                raise ProviderTransientError(
                    "Whisper transcription request timed out.",
                    provider=self.provider_name,
                    model=model,
                ) from exc
            except httpx.HTTPError as exc:
                raise ProviderTransientError(
                    "Network error communicating with Whisper transcription API.",
                    provider=self.provider_name,
                    model=model,
                ) from exc

            if resp.status_code == 429:
                raise ProviderRateLimitError(
                    "Whisper API rate limit reached.",
                    provider=self.provider_name,
                    model=model,
                )
            if resp.status_code >= 500:
                raise ProviderTransientError(
                    f"Whisper API server error ({resp.status_code}).",
                    provider=self.provider_name,
                    model=model,
                )
            if resp.status_code != 200:
                raise ProviderResponseError(
                    f"Whisper API rejected transcription request (status {resp.status_code}).",
                    provider=self.provider_name,
                    model=model,
                )

            payload = resp.json()
            raw_segments = payload.get("segments") or []
            segments = [
                TranscriptionSegment(
                    start_seconds=float(seg.get("start", 0.0)),
                    end_seconds=float(seg.get("end", 0.0)),
                    text=str(seg.get("text", "")).strip(),
                )
                for seg in raw_segments
                if str(seg.get("text", "")).strip()
            ]
            text = str(payload.get("text", "")).strip()
            detected_language = str(payload.get("language") or request.language or "en")
            return TranscriptionResponse(
                provider=self.provider_name,
                model=model,
                text=text,
                language=detected_language,
                segments=segments,
            )

        return await execute_with_resilience(
            _op,
            provider_name=self.provider_name,
            model=model,
            policy=self.retry_policy,
        )

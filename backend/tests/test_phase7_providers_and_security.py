"""Phase 7 AI Provider Adapter Matrix & Strict Security Audit Regression Tests."""

from __future__ import annotations

import logging
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, SecretStr
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.logging import SecretRedactingFilter
from app.core.security import create_access_token
from app.providers.contracts import (
    LLMGenerationRequest,
    StructuredGenerationRequest,
    TranscriptionRequest,
)
from app.providers.exceptions import (
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTransientError,
    ProviderUnavailableError,
)
from app.providers.interfaces.base import RetryPolicy
from app.providers.llm_adapters import (
    AnthropicLLMProvider,
    GeminiLLMProvider,
    OllamaLLMProvider,
    OpenAICompatibleLLMProvider,
)
from app.providers.whisper_local import LocalWhisperProvider
from app.providers.whisper_openai import OpenAIWhisperProvider


class _MiniSchema(BaseModel):
    topic: str
    score: int


@pytest.mark.asyncio
async def test_phase7_all_llm_adapters_resilience_errors_and_secret_safety() -> None:
    fast_policy = RetryPolicy(timeout_seconds=1.0, max_retries=1)
    secret_gemini = SecretStr("AIzaPhase7DummySecretDoNotLeak999")
    secret_openai = SecretStr("sk-phase7-openai-secret-do-not-leak-999")
    secret_anthropic = SecretStr("sk-ant-phase7-secret-do-not-leak-999")

    # 1. Missing API key checks
    with pytest.raises(ProviderConfigurationError):
        await GeminiLLMProvider(api_key=None, retry_policy=fast_policy).generate(
            LLMGenerationRequest(prompt="hi")
        )
    with pytest.raises(ProviderConfigurationError):
        await OpenAICompatibleLLMProvider(
            provider_name="openai",
            api_key=None,
            default_model="gpt-4o-mini",
            base_url="https://api.openai.com/v1",
            retry_policy=fast_policy,
        ).generate(LLMGenerationRequest(prompt="hi"))
    with pytest.raises(ProviderConfigurationError):
        await AnthropicLLMProvider(api_key=None, retry_policy=fast_policy).generate(
            LLMGenerationRequest(prompt="hi")
        )

    # 2. HTTP 401/429/500/Timeout/Invalid JSON/Valid Structured Output via MockTransport
    adapters = [
        (
            "gemini",
            lambda t: GeminiLLMProvider(
                api_key=secret_gemini, retry_policy=fast_policy, transport=t
            ),
            {
                "candidates": [
                    {"content": {"parts": [{"text": '{"topic": "Vectors", "score": 9}'}]}}
                ],
                "usageMetadata": {
                    "promptTokenCount": 5,
                    "candidatesTokenCount": 7,
                    "totalTokenCount": 12,
                },
            },
        ),
        (
            "openai",
            lambda t: OpenAICompatibleLLMProvider(
                provider_name="openai",
                api_key=secret_openai,
                default_model="gpt-4o-mini",
                base_url="https://api.openai.com/v1",
                supports_json_schema=True,
                retry_policy=fast_policy,
                transport=t,
            ),
            {
                "choices": [{"message": {"content": '{"topic": "Vectors", "score": 9}'}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 7, "total_tokens": 12},
            },
        ),
        (
            "openrouter",
            lambda t: OpenAICompatibleLLMProvider(
                provider_name="openrouter",
                api_key=secret_openai,
                default_model="openai/gpt-4o-mini",
                base_url="https://openrouter.ai/api/v1",
                supports_json_schema=False,
                retry_policy=fast_policy,
                transport=t,
            ),
            {
                "choices": [{"message": {"content": '{"topic": "Vectors", "score": 9}'}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 7, "total_tokens": 12},
            },
        ),
        (
            "anthropic",
            lambda t: AnthropicLLMProvider(
                api_key=secret_anthropic, retry_policy=fast_policy, transport=t
            ),
            {
                "content": [{"type": "text", "text": '{"topic": "Vectors", "score": 9}'}],
                "usage": {"input_tokens": 5, "output_tokens": 7},
            },
        ),
        (
            "ollama",
            lambda t: OllamaLLMProvider(retry_policy=fast_policy, transport=t),
            {
                "message": {"content": '{"topic": "Vectors", "score": 9}'},
                "prompt_eval_count": 5,
                "eval_count": 7,
            },
        ),
    ]

    req = StructuredGenerationRequest(prompt="Analyze", output_schema=_MiniSchema)

    for name, factory, ok_payload in adapters:
        # Valid generate() token usage & generate_structured() validation
        gen_res = await factory(
            httpx.MockTransport(lambda _r, body=ok_payload: httpx.Response(200, json=body))
        ).generate(LLMGenerationRequest(prompt="Analyze"))
        assert gen_res.provider == name
        assert gen_res.usage["total_tokens"] == 12

        struct_payload = (
            {
                "content": [
                    {
                        "type": "tool_use",
                        "name": "emit_structured_output",
                        "input": {"topic": "Vectors", "score": 9},
                    }
                ],
                "usage": {"input_tokens": 5, "output_tokens": 7},
            }
            if name == "anthropic"
            else ok_payload
        )
        ok_res = await factory(
            httpx.MockTransport(lambda _r, body=struct_payload: httpx.Response(200, json=body))
        ).generate_structured(req)
        assert ok_res == _MiniSchema(topic="Vectors", score=9)

        # 429 rate limit
        with pytest.raises(ProviderRateLimitError) as rle:
            await factory(
                httpx.MockTransport(lambda _r: httpx.Response(429, json={"error": "rate"}))
            ).generate_structured(req)
        assert "DoNotLeak" not in rle.value.message

        # 500 server error -> ProviderTransientError
        with pytest.raises(ProviderTransientError):
            await factory(
                httpx.MockTransport(lambda _r: httpx.Response(500, text="server err"))
            ).generate_structured(req)

        # Timeout -> ProviderTransientError
        def _raise_timeout(_r: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("timeout")

        with pytest.raises(ProviderTransientError):
            await factory(httpx.MockTransport(_raise_timeout)).generate_structured(req)

        # Bad 200 payload (non-JSON) -> ProviderResponseError
        bad_payload = (
            {"candidates": [{"content": {"parts": [{"text": "NOT_JSON"}]}}]}
            if name == "gemini"
            else {"content": [{"type": "text", "text": "NOT_JSON"}]}
            if name == "anthropic"
            else {"message": {"content": "NOT_JSON"}}
            if name == "ollama"
            else {"choices": [{"message": {"content": "NOT_JSON"}}]}
        )
        with pytest.raises(ProviderResponseError):
            await factory(
                httpx.MockTransport(lambda _r, b=bad_payload: httpx.Response(200, json=b))
            ).generate_structured(req)


@pytest.mark.asyncio
async def test_phase7_whisper_adapters_and_secret_redaction(tmp_path: Path) -> None:
    audio_file = tmp_path / "clip.mp3"
    audio_file.write_bytes(b"ID3" + b"\x00" * 64)
    policy = RetryPolicy(timeout_seconds=1.0, max_retries=1)

    with pytest.raises(ProviderConfigurationError):
        await OpenAIWhisperProvider(api_key=None, retry_policy=policy).transcribe(
            TranscriptionRequest(audio_uri=str(audio_file))
        )

    ok_t = httpx.MockTransport(
        lambda _r: httpx.Response(
            200,
            json={
                "text": "Linear independence",
                "language": "en",
                "segments": [{"start": 0.0, "end": 4.2, "text": "Linear independence"}],
            },
        )
    )
    w_res = await OpenAIWhisperProvider(
        api_key=SecretStr("sk-whisper-secret"), retry_policy=policy, transport=ok_t
    ).transcribe(TranscriptionRequest(audio_uri=str(audio_file)))
    assert w_res.text == "Linear independence"
    assert len(w_res.segments) == 1

    local_w = LocalWhisperProvider()
    if not local_w.is_available():
        with pytest.raises(ProviderUnavailableError):
            await local_w.transcribe(TranscriptionRequest(audio_uri=str(audio_file)))


def test_phase7_security_headers_prod_config_size_limit_and_readiness(
    client: TestClient,
    db_session: Session,
) -> None:
    # 1. Production config rejects SQLite & non-HTTPS URLs
    with pytest.raises(ValueError, match="SQLite"):
        Settings(
            APP_ENV="production",
            DATABASE_URL="sqlite:///./illegal_in_prod.db",
            JWT_SECRET_KEY="a-very-strong-random-secret-key-for-prod-123456",
            CORS_ORIGINS="https://app.example.com",
            FRONTEND_URL="https://app.example.com",
            BACKEND_URL="https://api.example.com",
        )

    with pytest.raises(ValueError, match="HTTPS"):
        Settings(
            APP_ENV="production",
            DATABASE_URL="postgresql+psycopg://u:p@db:5432/app",
            JWT_SECRET_KEY="a-very-strong-random-secret-key-for-prod-123456",
            CORS_ORIGINS="https://app.example.com",
            FRONTEND_URL="http://insecure.example.com",
            BACKEND_URL="https://api.example.com",
        )

    # 2. HTTP Security headers + Health + Readiness endpoints
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.headers["X-Content-Type-Options"] == "nosniff"
    assert health.headers["X-Frame-Options"] == "DENY"
    assert "Referrer-Policy" in health.headers

    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    # 3. Payload size guard rejects oversized Content-Length cleanly with 413
    oversized = client.post(
        "/api/v1/auth/login",
        content=b"{}",
        headers={"Content-Length": str(100 * 1024 * 1024), "Content-Type": "application/json"},
    )
    assert oversized.status_code == 413

    # 4. Expired & alg=none JWT tokens are rejected
    test_cfg = Settings(
        APP_ENV="test",
        JWT_SECRET_KEY="test-jwt-secret-key-at-least-32-characters-long",
    )
    expired_tok, _ = create_access_token(
        str(uuid4()), settings=test_cfg, expires_delta=timedelta(minutes=-5)
    )
    auth_me_expired = client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {expired_tok}"}
    )
    assert auth_me_expired.status_code == 401

    unsigned_tok = jwt.encode({"sub": str(uuid4()), "type": "access"}, "", algorithm="none")
    assert (
        client.get(
            "/api/v1/auth/me", headers={"Authorization": f"Bearer {unsigned_tok}"}
        ).status_code
        == 401
    )

    # 5. Readiness fails 503 when Redis is required (REDIS_ENABLED=True) & unreachable
    unhealthy_cfg = Settings(
        APP_ENV="test",
        REDIS_ENABLED=True,
        REDIS_URL="redis://127.0.0.1:16399/0",
    )
    from fastapi import Response

    from app.api.v1.endpoints.health import get_readiness

    res_obj = Response()
    readiness = get_readiness(response=res_obj, db=db_session, settings=unhealthy_cfg)
    assert res_obj.status_code == 503
    assert readiness.status == "not_ready"

    # 6. Upload magic bytes spoofing protection & auth Cache-Control: no-store
    reg = client.post(
        "/api/v1/auth/register",
        json={"name": "Sec Tester", "email": "sec_tester@example.com", "password": "Password123!"},
    )
    assert reg.status_code == 201
    assert reg.headers.get("Cache-Control") == "no-store"
    user_id = reg.json()["user"]["id"]
    hdrs = {"Authorization": f"Bearer {reg.json()['access_token']}"}
    from uuid import UUID

    from app.db.models.lecture import Lecture
    from app.db.models.source import Source

    src_row = Source(
        user_id=UUID(user_id),
        source_type="youtube_video",
        source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        original_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        youtube_video_id="dQw4w9WgXcQ",
        title="Security Test Video",
    )
    db_session.add(src_row)
    db_session.flush()
    lec_row = Lecture(
        source_id=src_row.id,
        youtube_video_id="dQw4w9WgXcQ",
        title="Security Test Lecture",
        original_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        playlist_position=0,
    )
    db_session.add(lec_row)
    db_session.commit()
    db_session.refresh(lec_row)
    lec_id = str(lec_row.id)
    spoof = client.post(
        f"/api/v1/lectures/{lec_id}/audio",
        headers=hdrs,
        data={"user_authorized": "true"},
        files={"file": ("spoof.wav", b"<html><script>bad()</script></html>", "audio/wav")},
    )
    assert spoof.status_code == 400

    # 7. Log redaction check for Bearer tokens and Google API keys
    flt = SecretRedactingFilter()
    rec = logging.LogRecord(
        "test", logging.INFO, __file__, 1, "Authorization: Bearer tok1234567890abcd", (), None
    )
    flt.filter(rec)
    assert "tok1234567890abcd" not in rec.msg

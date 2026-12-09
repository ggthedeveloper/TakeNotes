"""Provider-independent HTTPX LLM adapters for Gemini, OpenAI, Anthropic, OpenRouter, and Ollama."""

import json
import re
from typing import Any

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from app.providers.contracts import (
    LLMGenerationRequest,
    LLMGenerationResponse,
    ModelInfo,
    StructuredGenerationRequest,
    StructuredGenerationResponse,
)
from app.providers.exceptions import (
    ProviderConfigurationError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTransientError,
)
from app.providers.interfaces.base import (
    BaseLLMProvider,
    RetryPolicy,
    execute_with_resilience,
)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def _parse_json_schema_output(
    raw_text: str,
    schema_cls: type[BaseModel],
    *,
    provider: str,
    model: str,
) -> BaseModel:
    cleaned = _FENCE_RE.sub("", raw_text.strip()).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ProviderResponseError(
            f"Provider '{provider}' returned non-JSON structured output.",
            provider=provider,
            model=model,
        ) from exc
    try:
        return schema_cls.model_validate(parsed)
    except ValidationError as exc:
        raise ProviderResponseError(
            f"Provider '{provider}' output failed schema validation: {exc.error_count()} error(s).",
            provider=provider,
            model=model,
        ) from exc


def _schema_instruction(schema_cls: type[BaseModel]) -> str:
    schema_json = json.dumps(schema_cls.model_json_schema(), ensure_ascii=False)
    return (
        "Respond ONLY with valid JSON matching this JSON Schema (no markdown fences or prose):\n"
        f"{schema_json}"
    )


def _raise_for_http_status(status_code: int, *, provider: str, model: str) -> None:
    if status_code == 429:
        raise ProviderRateLimitError(
            f"Provider '{provider}' rate limit reached.",
            provider=provider,
            model=model,
        )
    if status_code >= 500:
        raise ProviderTransientError(
            f"Provider '{provider}' server error ({status_code}).",
            provider=provider,
            model=model,
        )
    if status_code in {401, 403}:
        raise ProviderConfigurationError(
            f"Provider '{provider}' authentication failed ({status_code}).",
            provider=provider,
            model=model,
        )
    if status_code != 200:
        raise ProviderResponseError(
            f"Provider '{provider}' rejected request (status {status_code}).",
            provider=provider,
            model=model,
        )


class GeminiLLMProvider(BaseLLMProvider):
    """Google Gemini generateContent REST adapter."""

    provider_name = "gemini"

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        default_model: str = "gemini-2.5-flash",
        base_url: str = "https://generativelanguage.googleapis.com/v1beta",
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
                "GEMINI_API_KEY is required for Google Gemini.",
                provider=self.provider_name,
                model=self.default_model,
            )
        return self._api_key.get_secret_value().strip()

    async def _call_gemini(
        self,
        *,
        model: str,
        prompt: str,
        system_prompt: str | None,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> tuple[str, dict[str, int]]:
        api_key = self._require_key()
        body: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            },
        }
        if system_prompt:
            body["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        if json_mode:
            body["generationConfig"]["responseMimeType"] = "application/json"

        try:
            async with httpx.AsyncClient(
                timeout=self.retry_policy.timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = await client.post(
                    f"{self._base_url}/models/{model}:generateContent",
                    headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise ProviderTransientError(
                "Gemini request timed out.", provider=self.provider_name, model=model
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderTransientError(
                "Network error calling Gemini API.", provider=self.provider_name, model=model
            ) from exc

        _raise_for_http_status(resp.status_code, provider=self.provider_name, model=model)
        payload = resp.json()
        candidates = payload.get("candidates") or []
        if not candidates:
            raise ProviderResponseError(
                "Gemini returned no candidate responses.",
                provider=self.provider_name,
                model=model,
            )
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        usage_raw = payload.get("usageMetadata", {})
        usage = {
            "prompt_tokens": int(usage_raw.get("promptTokenCount", 0)),
            "completion_tokens": int(usage_raw.get("candidatesTokenCount", 0)),
            "total_tokens": int(usage_raw.get("totalTokenCount", 0)),
        }
        return text, usage

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        model = self.resolve_model(request.model)

        async def _op() -> LLMGenerationResponse:
            text, usage = await self._call_gemini(
                model=model,
                prompt=request.prompt,
                system_prompt=request.system_prompt,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                json_mode=False,
            )
            return LLMGenerationResponse(
                provider=self.provider_name,
                model=model,
                content=text,
                usage=usage,
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured_with_usage(
        self,
        request: StructuredGenerationRequest,
    ) -> StructuredGenerationResponse:
        model = self.resolve_model(request.model)
        combined_system = (
            f"{request.system_prompt}\n\n{_schema_instruction(request.output_schema)}"
            if request.system_prompt
            else _schema_instruction(request.output_schema)
        )

        async def _op() -> StructuredGenerationResponse:
            text, usage = await self._call_gemini(
                model=model,
                prompt=request.prompt,
                system_prompt=combined_system,
                temperature=request.temperature,
                max_tokens=8192,
                json_mode=True,
            )
            validated = _parse_json_schema_output(
                text, request.output_schema, provider=self.provider_name, model=model
            )
            return StructuredGenerationResponse(
                provider=self.provider_name,
                model=model,
                output=validated,
                usage=usage,
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured(self, request: StructuredGenerationRequest) -> BaseModel:
        return (await self.generate_structured_with_usage(request)).output

    def get_model_info(self, model: str | None = None) -> ModelInfo:
        return ModelInfo(
            provider=self.provider_name,
            model=self.resolve_model(model),
            capabilities=["llm", "structured_output", "json_mode"],
            context_window=1_000_000,
            supports_structured_output=True,
            is_mock=False,
        )


class OpenAICompatibleLLMProvider(BaseLLMProvider):
    """Adapter for OpenAI and OpenRouter chat-completions APIs."""

    def __init__(
        self,
        *,
        provider_name: str,
        api_key: SecretStr | None,
        default_model: str,
        base_url: str,
        supports_json_schema: bool = True,
        retry_policy: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(default_model=default_model, retry_policy=retry_policy)
        self.provider_name = provider_name
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._supports_json_schema = supports_json_schema
        self._transport = transport

    def _require_key(self) -> str:
        if self._api_key is None or not self._api_key.get_secret_value().strip():
            env_hint = "OPENAI_API_KEY" if self.provider_name == "openai" else "OPENROUTER_API_KEY"
            raise ProviderConfigurationError(
                f"{env_hint} is required for provider '{self.provider_name}'.",
                provider=self.provider_name,
                model=self.default_model,
            )
        return self._api_key.get_secret_value().strip()

    async def _call_chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, int]]:
        api_key = self._require_key()
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format is not None:
            body["response_format"] = response_format

        try:
            async with httpx.AsyncClient(
                timeout=self.retry_policy.timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = await client.post(
                    f"{self._base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise ProviderTransientError(
                f"{self.provider_name} request timed out.",
                provider=self.provider_name,
                model=model,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderTransientError(
                f"Network error calling {self.provider_name}.",
                provider=self.provider_name,
                model=model,
            ) from exc

        _raise_for_http_status(resp.status_code, provider=self.provider_name, model=model)
        payload = resp.json()
        choices = payload.get("choices") or []
        if not choices:
            raise ProviderResponseError(
                f"{self.provider_name} returned no completion choices.",
                provider=self.provider_name,
                model=model,
            )
        content = str(choices[0].get("message", {}).get("content", "")).strip()
        usage_raw = payload.get("usage", {})
        usage = {
            "prompt_tokens": int(usage_raw.get("prompt_tokens", 0)),
            "completion_tokens": int(usage_raw.get("completion_tokens", 0)),
            "total_tokens": int(usage_raw.get("total_tokens", 0)),
        }
        return content, usage

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        model = self.resolve_model(request.model)
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        async def _op() -> LLMGenerationResponse:
            content, usage = await self._call_chat(
                model=model,
                messages=messages,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
            )
            return LLMGenerationResponse(
                provider=self.provider_name,
                model=model,
                content=content,
                usage=usage,
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured_with_usage(
        self,
        request: StructuredGenerationRequest,
    ) -> StructuredGenerationResponse:
        model = self.resolve_model(request.model)
        sys_msg = (
            f"{request.system_prompt}\n\n{_schema_instruction(request.output_schema)}"
            if request.system_prompt
            else _schema_instruction(request.output_schema)
        )
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": request.prompt},
        ]
        response_format: dict[str, Any] = (
            {
                "type": "json_schema",
                "json_schema": {
                    "name": request.output_schema.__name__,
                    "schema": request.output_schema.model_json_schema(),
                },
            }
            if self._supports_json_schema
            else {"type": "json_object"}
        )

        async def _op() -> StructuredGenerationResponse:
            content, usage = await self._call_chat(
                model=model,
                messages=messages,
                temperature=request.temperature,
                max_tokens=8192,
                response_format=response_format,
            )
            validated = _parse_json_schema_output(
                content, request.output_schema, provider=self.provider_name, model=model
            )
            return StructuredGenerationResponse(
                provider=self.provider_name,
                model=model,
                output=validated,
                usage=usage,
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured(self, request: StructuredGenerationRequest) -> BaseModel:
        return (await self.generate_structured_with_usage(request)).output

    def get_model_info(self, model: str | None = None) -> ModelInfo:
        return ModelInfo(
            provider=self.provider_name,
            model=self.resolve_model(model),
            capabilities=["llm", "structured_output"],
            context_window=128_000,
            supports_structured_output=True,
            is_mock=False,
        )


class AnthropicLLMProvider(BaseLLMProvider):
    """Anthropic Messages API adapter with tool-use structured output."""

    provider_name = "anthropic"

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        default_model: str = "claude-sonnet-4-20250514",
        base_url: str = "https://api.anthropic.com/v1",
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
                "ANTHROPIC_API_KEY is required for Anthropic.",
                provider=self.provider_name,
                model=self.default_model,
            )
        return self._api_key.get_secret_value().strip()

    async def _post_messages(self, *, model: str, body: dict[str, Any]) -> dict[str, Any]:
        api_key = self._require_key()
        try:
            async with httpx.AsyncClient(
                timeout=self.retry_policy.timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = await client.post(
                    f"{self._base_url}/messages",
                    headers={
                        "x-api-key": api_key,
                        "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json",
                    },
                    json=body,
                )
        except httpx.TimeoutException as exc:
            raise ProviderTransientError(
                "Anthropic request timed out.", provider=self.provider_name, model=model
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderTransientError(
                "Network error calling Anthropic API.", provider=self.provider_name, model=model
            ) from exc

        _raise_for_http_status(resp.status_code, provider=self.provider_name, model=model)
        return resp.json()

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        model = self.resolve_model(request.model)
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": request.max_tokens,
            "temperature": request.temperature,
            "messages": [{"role": "user", "content": request.prompt}],
        }
        if request.system_prompt:
            body["system"] = request.system_prompt

        async def _op() -> LLMGenerationResponse:
            payload = await self._post_messages(model=model, body=body)
            blocks = payload.get("content") or []
            text = "".join(
                str(b.get("text", "")) for b in blocks if b.get("type") == "text"
            ).strip()
            usage_raw = payload.get("usage", {})
            in_tok = int(usage_raw.get("input_tokens", 0))
            out_tok = int(usage_raw.get("output_tokens", 0))
            return LLMGenerationResponse(
                provider=self.provider_name,
                model=model,
                content=text,
                usage={
                    "prompt_tokens": in_tok,
                    "completion_tokens": out_tok,
                    "total_tokens": in_tok + out_tok,
                },
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured_with_usage(
        self,
        request: StructuredGenerationRequest,
    ) -> StructuredGenerationResponse:
        model = self.resolve_model(request.model)
        tool_name = "emit_structured_output"
        body: dict[str, Any] = {
            "model": model,
            "max_tokens": 8192,
            "temperature": request.temperature,
            "messages": [{"role": "user", "content": request.prompt}],
            "tools": [
                {
                    "name": tool_name,
                    "description": "Emit structured JSON output matching the required schema.",
                    "input_schema": request.output_schema.model_json_schema(),
                }
            ],
            "tool_choice": {"type": "tool", "name": tool_name},
        }
        if request.system_prompt:
            body["system"] = request.system_prompt

        async def _op() -> StructuredGenerationResponse:
            payload = await self._post_messages(model=model, body=body)
            blocks = payload.get("content") or []
            tool_input: dict[str, Any] | None = None
            for block in blocks:
                if block.get("type") == "tool_use" and block.get("name") == tool_name:
                    tool_input = block.get("input")
                    break
            if tool_input is None:
                raise ProviderResponseError(
                    "Anthropic did not emit structured tool_use output.",
                    provider=self.provider_name,
                    model=model,
                )
            try:
                validated = request.output_schema.model_validate(tool_input)
            except ValidationError as exc:
                raise ProviderResponseError(
                    f"Anthropic structured output failed schema validation: "
                    f"{exc.error_count()} error(s).",
                    provider=self.provider_name,
                    model=model,
                ) from exc
            usage_raw = payload.get("usage", {})
            in_tok = int(usage_raw.get("input_tokens", 0))
            out_tok = int(usage_raw.get("output_tokens", 0))
            return StructuredGenerationResponse(
                provider=self.provider_name,
                model=model,
                output=validated,
                usage={
                    "prompt_tokens": in_tok,
                    "completion_tokens": out_tok,
                    "total_tokens": in_tok + out_tok,
                },
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured(self, request: StructuredGenerationRequest) -> BaseModel:
        return (await self.generate_structured_with_usage(request)).output

    def get_model_info(self, model: str | None = None) -> ModelInfo:
        return ModelInfo(
            provider=self.provider_name,
            model=self.resolve_model(model),
            capabilities=["llm", "structured_output", "tool_use"],
            context_window=200_000,
            supports_structured_output=True,
            is_mock=False,
        )


class OllamaLLMProvider(BaseLLMProvider):
    """Local Ollama /api/chat adapter."""

    provider_name = "ollama"

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        default_model: str = "llama3.2",
        retry_policy: RetryPolicy | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        super().__init__(default_model=default_model, retry_policy=retry_policy)
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    async def _call_ollama(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        fmt: dict[str, Any] | str | None = None,
    ) -> tuple[str, dict[str, int]]:
        body: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if fmt is not None:
            body["format"] = fmt

        try:
            async with httpx.AsyncClient(
                timeout=self.retry_policy.timeout_seconds,
                transport=self._transport,
            ) as client:
                resp = await client.post(f"{self._base_url}/api/chat", json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTransientError(
                "Ollama request timed out.", provider=self.provider_name, model=model
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderTransientError(
                "Could not connect to local Ollama server.",
                provider=self.provider_name,
                model=model,
            ) from exc

        _raise_for_http_status(resp.status_code, provider=self.provider_name, model=model)
        payload = resp.json()
        content = str(payload.get("message", {}).get("content", "")).strip()
        in_tok = int(payload.get("prompt_eval_count", 0))
        out_tok = int(payload.get("eval_count", 0))
        return content, {
            "prompt_tokens": in_tok,
            "completion_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
        }

    async def generate(self, request: LLMGenerationRequest) -> LLMGenerationResponse:
        model = self.resolve_model(request.model)
        messages: list[dict[str, str]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.append({"role": "user", "content": request.prompt})

        async def _op() -> LLMGenerationResponse:
            content, usage = await self._call_ollama(
                model=model, messages=messages, temperature=request.temperature
            )
            return LLMGenerationResponse(
                provider=self.provider_name, model=model, content=content, usage=usage
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured_with_usage(
        self,
        request: StructuredGenerationRequest,
    ) -> StructuredGenerationResponse:
        model = self.resolve_model(request.model)
        sys_msg = (
            f"{request.system_prompt}\n\n{_schema_instruction(request.output_schema)}"
            if request.system_prompt
            else _schema_instruction(request.output_schema)
        )
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": request.prompt},
        ]

        async def _op() -> StructuredGenerationResponse:
            content, usage = await self._call_ollama(
                model=model,
                messages=messages,
                temperature=request.temperature,
                fmt=request.output_schema.model_json_schema(),
            )
            validated = _parse_json_schema_output(
                content, request.output_schema, provider=self.provider_name, model=model
            )
            return StructuredGenerationResponse(
                provider=self.provider_name,
                model=model,
                output=validated,
                usage=usage,
            )

        return await execute_with_resilience(
            _op, provider_name=self.provider_name, model=model, policy=self.retry_policy
        )

    async def generate_structured(self, request: StructuredGenerationRequest) -> BaseModel:
        return (await self.generate_structured_with_usage(request)).output

    def get_model_info(self, model: str | None = None) -> ModelInfo:
        return ModelInfo(
            provider=self.provider_name,
            model=self.resolve_model(model),
            capabilities=["llm", "structured_output"],
            context_window=32_768,
            supports_structured_output=True,
            is_mock=False,
        )

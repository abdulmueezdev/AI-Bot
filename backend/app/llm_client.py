"""Ordered OpenAI-compatible chat providers."""

import time
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass

import httpx
import structlog
from pydantic import BaseModel, Field, ValidationError

from app.config import Settings, get_settings
from app.llm_stream import ProviderChoice, VisibleText, read_stream
from app.prompt_builder import PromptResult

logger = structlog.get_logger(__name__)


class LLMRequestError(Exception):
    """Provider rejected the request as invalid."""


class LLMUnavailableError(Exception):
    """Raised when all LLM providers have failed."""


@dataclass(frozen=True)
class LLMResponse:
    """Response from an LLM call."""

    text: str
    model_used: str
    provider: str
    tokens_used: int
    latency_ms: float


@dataclass(frozen=True)
class _Provider:
    name: str
    base_url: str
    model: str
    key: str
    options: dict[str, object]


def _providers(settings: Settings) -> list[_Provider]:
    """Build ordered slots with independent authentication and decoding controls."""
    slots = []
    if settings.groq_api_key:
        slots.append(
            _Provider(
                "groq",
                "https://api.groq.com/openai/v1",
                settings.groq_model,
                settings.groq_api_key,
                {"reasoning_effort": "none"}
                if settings.groq_model.startswith("qwen/")
                else {},
            )
        )
    if settings.gemini_api_key and settings.google_model:
        slots.append(
            _Provider(
                "google",
                "https://generativelanguage.googleapis.com/v1beta/openai",
                settings.google_model,
                settings.gemini_api_key,
                {"reasoning_effort": "minimal"}
                if settings.google_model.startswith("gemini-3")
                else {},
            )
        )
    if settings.cloudflare_account_id and settings.cloudflare_api_token:
        slots.append(
            _Provider(
                "cloudflare",
                f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}/ai/v1",
                settings.cloudflare_model,
                settings.cloudflare_api_token,
                {"chat_template_kwargs": {"enable_thinking": False}}
                if settings.cloudflare_model.startswith("@cf/qwen/")
                else {},
            )
        )
    if settings.openrouter_api_key:
        slots.append(
            _Provider(
                "openrouter",
                "https://openrouter.ai/api/v1",
                settings.openrouter_model,
                settings.openrouter_api_key,
                {"reasoning": {"enabled": False, "exclude": True}},
            )
        )
    if settings.custom_lora_base_url:
        slots.append(
            _Provider(
                "custom_lora",
                settings.custom_lora_base_url.rstrip("/"),
                settings.custom_lora_model,
                settings.custom_lora_api_key,
                {},
            )
        )
    return slots


async def generate(
    prompt: PromptResult,
    *,
    clone_id: str,
    session_id: str = "unknown",
) -> LLMResponse:
    """Try each configured provider once, preserving request validation failures."""
    async with aclosing(_route(prompt, stream=False)) as results:
        return await anext(results)


def generate_stream(
    prompt: PromptResult, *, clone_id: str, session_id: str = "unknown"
) -> AsyncGenerator[LLMResponse, None]:
    """Yield visible deltas. Callers should close the iterator on disconnect."""
    return _route(prompt, stream=True)


async def _route(
    prompt: PromptResult, *, stream: bool
) -> AsyncGenerator[LLMResponse, None]:
    """Retry only while no visible response has been delivered."""
    settings = get_settings()
    payload = {
        "messages": [
            {"role": "system", "content": prompt.system_prompt.strip()},
            {"role": "user", "content": prompt.user_prompt},
        ],
        "temperature": settings.llm_temperature,
        "top_p": settings.llm_top_p,
        "frequency_penalty": settings.llm_frequency_penalty,
        "presence_penalty": settings.llm_presence_penalty,
        "max_tokens": 640 if prompt.long_form else min(settings.max_output_tokens, 320),
    }
    if stream:
        payload["stream"] = True
    emitted = False
    start = time.monotonic()
    async with httpx.AsyncClient(timeout=20.0) as client:
        for slot in _providers(settings):
            try:
                async with client.stream(
                    "POST",
                    f"{slot.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {slot.key}"} if slot.key else {},
                    json={**payload, **slot.options, "model": slot.model},
                ) as response:
                    if response.status_code in (400, 413, 422):
                        raise LLMRequestError
                    response.raise_for_status()
                    async for text, tokens in _results(response, stream):
                        emitted = True
                        yield LLMResponse(
                            text=text,
                            model_used=slot.model,
                            provider=slot.name,
                            tokens_used=tokens,
                            latency_ms=(time.monotonic() - start) * 1000,
                        )
                    if emitted:
                        return
            except (httpx.HTTPError, ValidationError) as exc:
                logger.warning("llm_provider_failed", provider=slot.name)
                if emitted:
                    raise LLMUnavailableError("Provider stream interrupted") from exc
    raise LLMUnavailableError("All providers unavailable")


class _Message(BaseModel):
    content: str = Field(pattern=r"\S")


class _Choice(ProviderChoice):
    message: _Message


class _Usage(BaseModel):
    total_tokens: int = 0


class _Completion(BaseModel):
    choices: list[_Choice] = Field(min_length=1)
    usage: _Usage | None = None


async def _results(
    response: httpx.Response, stream: bool
) -> AsyncIterator[tuple[str, int]]:
    """Validate provider output and yield visible text with available token counts."""
    if stream:
        async for delta in read_stream(response):
            yield delta, 0
        return
    completion = _Completion.model_validate_json(await response.aread())
    text = VisibleText().feed(completion.choices[0].message.content, final=True).strip()
    if text:
        yield text, completion.usage.total_tokens if completion.usage else 0

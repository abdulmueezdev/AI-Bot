"""Ordered OpenAI-compatible chat providers."""

import re
import time
from dataclasses import dataclass

import httpx
import structlog
from pydantic import BaseModel, Field, ValidationError

from app.config import Settings, get_settings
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


def _visible_text(content: str) -> str:
    """Discard nested and unfinished thought blocks before returning prose."""
    parts = []
    depth = start = 0
    for tag in re.finditer(
        r"<(/?)(?:think|thinking|thought|reasoning)\b[^>]*>", content, re.I
    ):
        if not depth:
            if tag[1]:
                parts.clear()
            else:
                parts.append(content[start : tag.start()])
        depth = max(0, depth - 1) if tag[1] else depth + 1
        start = tag.end()
    if not depth:
        parts.append(content[start:])
    return "".join(parts).strip()


async def generate(
    prompt: PromptResult,
    *,
    clone_id: str,
    session_id: str = "unknown",
) -> LLMResponse:
    """Try each configured provider once, preserving request validation failures."""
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
        "max_tokens": settings.max_output_tokens,
    }
    start = time.monotonic()
    async with httpx.AsyncClient(timeout=20.0) as client:
        for slot in _providers(settings):
            try:
                response = await client.post(
                    f"{slot.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {slot.key}"} if slot.key else {},
                    json={**payload, **slot.options, "model": slot.model},
                )
                if response.status_code in (400, 413, 422):
                    raise LLMRequestError
                response.raise_for_status()
                completion = _Completion.model_validate_json(response.content)
            except (httpx.HTTPError, ValidationError):
                logger.warning("llm_provider_failed", provider=slot.name)
                continue
            text = _visible_text(completion.choices[0].message.content)
            if not text:
                continue
            return LLMResponse(
                text=text,
                model_used=slot.model,
                provider=slot.name,
                tokens_used=completion.usage.total_tokens if completion.usage else 0,
                latency_ms=(time.monotonic() - start) * 1000,
            )
    raise LLMUnavailableError("All providers unavailable")


class _Message(BaseModel):
    content: str = Field(pattern=r"\S")


class _Choice(BaseModel):
    message: _Message


class _Usage(BaseModel):
    total_tokens: int = 0


class _Completion(BaseModel):
    choices: list[_Choice] = Field(min_length=1)
    usage: _Usage | None = None

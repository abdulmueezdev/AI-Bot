"""Ordered OpenAI-compatible chat providers."""

import time
from dataclasses import dataclass

import httpx
import structlog
from pydantic import BaseModel, Field, ValidationError

from app.config import get_settings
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


async def generate(
    prompt: PromptResult,
    *,
    clone_id: str,
    session_id: str = "unknown",
) -> LLMResponse:
    """Try each configured provider once, preserving request validation failures."""
    settings = get_settings()
    slots = (
        (
            "groq",
            "https://api.groq.com/openai/v1",
            settings.groq_model,
            settings.groq_api_key,
        ),
        (
            "openrouter",
            "https://openrouter.ai/api/v1",
            settings.openrouter_model,
            settings.openrouter_api_key,
        ),
    )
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
        for provider, base_url, model, key in slots:
            if not key:
                continue
            try:
                response = await client.post(
                    f"{base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {key}"},
                    json={**payload, "model": model},
                )
                if response.status_code in (400, 413, 422):
                    raise LLMRequestError
                response.raise_for_status()
                completion = _Completion.model_validate_json(response.content)
            except (httpx.HTTPError, ValidationError):
                logger.warning("llm_provider_failed", provider=provider)
                continue
            return LLMResponse(
                text=completion.choices[0].message.content,
                model_used=model,
                provider=provider,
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

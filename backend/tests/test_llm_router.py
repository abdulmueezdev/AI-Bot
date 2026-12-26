"""Exercise both chat providers without network access."""

import json
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm_client import LLMRequestError, LLMResponse, generate
from app.main import app
from app.prompt_builder import PromptResult


def _make_prompt_result() -> PromptResult:
    """Create a minimal PromptResult for testing."""
    return PromptResult(
        system_prompt="You are Alucard.",
        user_prompt="Hello",
        total_tokens=50,
        context_chunks_used=1,
        used_fallback=False,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("first", [200, 429, 503, "timeout", 400, 422, "empty"])
async def test_provider_order(first: int | str) -> None:
    """Inspect wire payloads, bounded attempts and client cleanup."""
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            if first == "timeout":
                raise httpx.ReadTimeout("timeout")
            if first == "empty":
                return httpx.Response(200, json={"choices": []})
            if isinstance(first, int) and first != 200:
                return httpx.Response(first)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "A letter."}}],
                "usage": {"total_tokens": 50},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    settings = Settings.model_validate(
        {
            "groq_api_key": "primary",
            "openrouter_api_key": "fallback",
            "gemini_api_key": "dummy",
            "supabase_url": "https://example.org",
            "supabase_key": "dummy",
        }
    )
    with (
        patch("app.llm_client.httpx.AsyncClient", return_value=client),
        patch("app.llm_client.get_settings", return_value=settings),
    ):
        if first in (400, 422):
            with pytest.raises(LLMRequestError):
                await generate(_make_prompt_result(), clone_id="alucard")
        else:
            result = await generate(_make_prompt_result(), clone_id="alucard")
            assert isinstance(result, LLMResponse)
            assert result.text == "A letter."
            assert result.tokens_used == 50
            assert result.latency_ms >= 0
            assert result.provider == ("groq" if first == 200 else "openrouter")
            assert result.model_used == json.loads(requests[-1].content)["model"]

    assert client.is_closed
    assert len(requests) == (1 if first in (200, 400, 422) else 2)
    assert requests[0].url.host == "api.groq.com"
    assert requests[0].headers["authorization"] == "Bearer primary"
    assert json.loads(requests[0].content) == {
        "model": "qwen/qwen3.8-27b",
        "messages": [
            {"role": "system", "content": "You are Alucard."},
            {"role": "user", "content": "Hello"},
        ],
        "temperature": 0.85,
        "top_p": 0.92,
        "presence_penalty": 0.25,
        "frequency_penalty": 0.15,
        "max_tokens": 512,
    }
    if len(requests) == 2:
        assert requests[1].url.host == "openrouter.ai"
        assert requests[1].headers["authorization"] == "Bearer fallback"
        assert (
            json.loads(requests[1].content)["model"] == "google/gemma-4-26b-a4b-it:free"
        )


def test_exhaustion() -> None:
    """Route actual provider exhaustion through the JSON endpoint."""
    attempts: list[str] = []

    def unavailable(request: httpx.Request) -> httpx.Response:
        attempts.append(json.loads(request.content)["model"])
        return httpx.Response(503)

    async def chat(**kwargs: object) -> LLMResponse:
        return await generate(_make_prompt_result(), clone_id="alucard")

    client = httpx.AsyncClient(transport=httpx.MockTransport(unavailable))
    with (
        patch("app.llm_client.httpx.AsyncClient", return_value=client),
        patch("app.router.handle_chat", side_effect=chat),
    ):
        response = TestClient(app).post("/chat/alucard", json={"message": "Hello"})
    assert client.is_closed
    assert len(attempts) == 2
    assert response.status_code == 503
    assert response.json() == {"detail": {"code": "llm_unavailable", "retryable": True}}

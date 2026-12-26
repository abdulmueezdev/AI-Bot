"""Exercise both HTTP transports with offline storage and provider responses."""

import json
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import AuthenticatedUser
from app.main import app
from tests.test_llm_router import _router_settings
from tests.test_llm_stream import DONE, event

pytestmark = pytest.mark.parametrize("route", ["/chat", "/api/chat/stream"])


@pytest.mark.parametrize(
    "clone,message,status",
    [
        ("unknown", "Hello", 404),
        ("alucard", "   ", 422),
        ("alucard", "x" * 2001, 422),
    ],
)
def test_invalid_turn(route: str, clone: str, message: str, status: int) -> None:
    """Reject invalid turns before retrieval or generation."""
    with patch("app.orchestrator.embed_query") as embed:
        response = TestClient(app).post(f"{route}/{clone}", json={"message": message})
    assert response.status_code == status
    embed.assert_not_called()


@pytest.mark.parametrize("status", [200, 422, 503])
def test_provider_failover(
    route: str, status: int, memory: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Check configured model selection, complete prose and terminal errors."""
    monkeypatch.setenv("CLONE_DATA_DIR", "./clones")
    monkeypatch.setenv("GROQ_MODEL", "fixture-primary")
    monkeypatch.setenv("OPENROUTER_MODEL", "fixture-secondary")
    settings = _router_settings()
    streaming = route == "/api/chat/stream"
    parts = ["The clerk read the same letter again. " * 12, "Čapek waited."]
    prose = "".join(parts)
    models: list[str] = []

    def respond(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        models.append(payload["model"])
        assert payload.get("stream", False) is streaming
        assert payload["max_tokens"] == 512
        if len(models) == 1:
            return httpx.Response(429)
        if status != 200:
            return httpx.Response(status)
        if streaming:
            return httpx.Response(200, content=b"".join(map(event, parts)) + DONE)
        return httpx.Response(200, json={"choices": [{"message": {"content": prose}}]})

    provider = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    auth_user = AuthenticatedUser(
        user_id="11111111-1111-1111-1111-111111111111", access_token="tok"
    )
    with (
        patch("app.auth.verify_bearer_token", new_callable=AsyncMock, return_value=auth_user),
        patch("app.llm_client.get_settings", return_value=settings),
        patch("app.llm_client.httpx.AsyncClient", return_value=provider),
    ):
        response = TestClient(app).post(
            f"{route}/alucard",
            headers={"Authorization": "Bearer tok"},
            json={"message": "Hello", "session_id": "s"},
        )
    assert models == ["fixture-primary", "fixture-secondary"]
    assert response.status_code == status
    if status != 200:
        memory.store_interaction.assert_not_awaited()
        assert response.json() == {
            "detail": (
                "Invalid generation request."
                if status == 422
                else {"code": "llm_unavailable", "retryable": True}
            )
        }
        return

    memory.store_interaction.assert_awaited_once()
    if streaming:
        assert response.headers["content-type"].startswith("text/event-stream")
        frames = response.text.split("\n\n")
        assert frames[-2:] == ["data: [DONE]", ""]
        deltas = [json.loads(frame.removeprefix("data: ")) for frame in frames[:-2]]
        message_id = UUID(deltas[0]["message_id"]).hex
        assert "".join(delta["token"] for delta in deltas) == prose
        for delta in deltas:
            assert delta == dict(
                token=delta["token"],
                citations=["diaries.md"],
                memory_hits_count=1,
                message_id=message_id,
            )
    else:
        body = response.json()
        assert body["latency_ms"] >= 0
        assert body == dict(
            response=prose,
            clone_id="alucard",
            session_id="s",
            model_used=models[-1],
            context_chunks_used=1,
            latency_ms=body["latency_ms"],
        )

"""Exercise SSE through the application with a controlled provider."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import AuthenticatedUser
from app.main import app
from tests.test_llm_stream import DONE, Wire, event

URL = "/api/chat/stream/alucard"
USER_ID = "11111111-1111-1111-1111-111111111111"


@pytest.mark.parametrize("status", [200, 422, 503, 502])
def test_chat_stream(memory: MagicMock, status: int) -> None:
    """Distinguish HTTP errors, interrupted streams and complete turns."""
    interrupted = status == 502
    wire = Wire(event("A\n\ndata: B") + (b"" if interrupted else event("Č") + DONE))
    auth_user = AuthenticatedUser(user_id=USER_ID, access_token="tok")

    def respond(request: httpx.Request) -> httpx.Response:
        if status in (422, 503):
            return httpx.Response(status)
        return httpx.Response(200, stream=wire)

    provider = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with (
        patch(
            "app.auth.verify_bearer_token",
            new_callable=AsyncMock,
            return_value=auth_user,
        ),
        patch("app.llm_client.httpx.AsyncClient", return_value=provider),
    ):
        response = TestClient(app).post(
            URL,
            headers={"Authorization": "Bearer tok"},
            json={"message": "Hello", "session_id": "s"},
        )
    if status in (422, 503):
        assert response.status_code == status
        if status == 503:
            assert response.json()["detail"] == {
                "code": "llm_unavailable",
                "retryable": True,
            }
        memory.store_interaction.assert_not_awaited()
        return

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert wire.closed
    frames = response.text.split("\n\n")
    assert frames.pop() == ""
    first = json.loads(frames[0].removeprefix("data: "))
    assert first["message_id"]
    assert first == {
        "token": "A\n\ndata: B",
        "message_id": first["message_id"],
        "citations": ["diaries.md"],
        "memory_hits_count": 1,
    }
    if interrupted:
        assert len(frames) == 2
        assert frames[1].startswith("event: error\ndata: ")
        assert json.loads(frames[1].split("data: ")[1]) == {
            "code": "stream_interrupted",
            "message_id": first["message_id"],
        }
        memory.store_interaction.assert_not_awaited()
    else:
        assert json.loads(frames[1].removeprefix("data: ")) == {**first, "token": "Č"}
        assert frames[2:] == ["data: [DONE]"]
        memory.store_interaction.assert_awaited_once_with(
            clone_id="alucard",
            session_id="s",
            user_message="Hello",
            assistant_response="A\n\ndata: BČ",
            auth=auth_user,
            message_id=first["message_id"],
        )


def test_stream_validation() -> None:
    """Reject invalid input before starting an event stream."""
    client = TestClient(app)
    assert client.post(URL, json={"message": " \u0000 "}).status_code == 422
    assert client.post(URL + "unknown", json={"message": "Hi"}).status_code == 404


@pytest.mark.parametrize("stream", [True, False])
@pytest.mark.parametrize(
    "message,limit",
    [("Hello", 320), ("Don't explain in detail", 320), ("Explain in detail", 640)],
)
def test_length_cutoff(
    memory: MagicMock, stream: bool, message: str, limit: int
) -> None:
    """A provider cutoff must never create a rateable turn or start extraction."""
    limits = []

    def respond(request: httpx.Request) -> httpx.Response:
        limits.append(json.loads(request.content)["max_tokens"])
        choice = {
            "finish_reason": "length",
            "message": {"content": "partial"},
            "delta": {},
        }
        body = {"choices": [choice]}
        if stream:
            terminal = f"data: {json.dumps(body)}\n\n".encode()
            return httpx.Response(200, stream=Wire(event("partial") + terminal + DONE))
        return httpx.Response(200, json=body)

    user = AuthenticatedUser(user_id=USER_ID, access_token="tok")
    provider = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with (
        patch(
            "app.auth.verify_bearer_token", new_callable=AsyncMock, return_value=user
        ),
        patch("app.llm_client.httpx.AsyncClient", return_value=provider),
        patch("app.orchestrator.record_completed_message") as snapshot,
    ):
        response = TestClient(app).post(
            URL if stream else "/chat/alucard",
            headers={"Authorization": "Bearer tok"},
            json={"message": message},
        )
    assert set(limits) == {limit}
    if stream:
        assert "stream_interrupted" in response.text and "[DONE]" not in response.text
        assert len(limits) == 1
    else:
        assert response.status_code == 503
        assert response.json()["detail"]["code"] == "llm_unavailable"
    snapshot.assert_not_called()
    memory.store_interaction.assert_not_awaited()


def test_production_preflights(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only configured origins can preflight authenticated chat."""
    from fastapi import FastAPI

    from app.config import get_settings
    from app.main import configure_cors

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("FRONTEND_URL", "https://chat.example")
    monkeypatch.setenv(
        "ALLOWED_CORS_ORIGINS", "https://one.example, https://two.vercel.app, *"
    )
    application = FastAPI()
    configure_cors(application, get_settings())
    client = TestClient(application)
    for origin in (
        "https://chat.example",
        "https://one.example",
        "https://two.vercel.app",
        "https://other.vercel.app",
        "http://localhost:3000",
    ):
        result = client.options(
            URL,
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        if origin in ("https://other.vercel.app", "http://localhost:3000"):
            assert result.status_code == 400
            assert "access-control-allow-origin" not in result.headers
        else:
            assert result.status_code == 200
            assert result.headers["access-control-allow-origin"] == origin

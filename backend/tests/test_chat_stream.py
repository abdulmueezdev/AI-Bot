"""Exercise SSE through the application with a controlled provider."""

import json
from collections.abc import Iterator
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.vector_store import RetrievalResult
from tests.test_llm_stream import DONE, Wire, event

URL = "/api/chat/stream/alucard"


@pytest.fixture
def memory(mock_retrieval_results: list[RetrievalResult]) -> Iterator[MagicMock]:
    """Supply deterministic retrieval and keep writes in the fixture."""
    manager = MagicMock()
    manager._check_session_timeout.return_value = False
    manager.get_session_context = AsyncMock(return_value=[])
    manager.get_entity_context = AsyncMock(return_value=[])
    manager.get_episodic_context = AsyncMock(return_value=["episode"])
    manager.get_dialectic_context = AsyncMock(return_value=[])
    manager.store_interaction = AsyncMock()
    with (
        patch("app.orchestrator.get_memory_manager", return_value=manager),
        patch("app.orchestrator.embed_query", return_value=[0.1]),
        patch("app.orchestrator.vector_query", return_value=mock_retrieval_results[:1]),
    ):
        yield manager


@pytest.mark.parametrize("status", [200, 422, 503, 502])
def test_chat_stream(memory: MagicMock, status: int) -> None:
    """Distinguish HTTP errors, interrupted streams and complete turns."""
    interrupted = status == 502
    wire = Wire(event("A\n\ndata: B") + (b"" if interrupted else event("Č") + DONE))

    def respond(request: httpx.Request) -> httpx.Response:
        if status in (422, 503):
            return httpx.Response(status)
        return httpx.Response(200, stream=wire)

    provider = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with patch("app.llm_client.httpx.AsyncClient", return_value=provider):
        response = TestClient(app).post(URL, json={"message": "Hello", "session_id": "s"})
    if status in (422, 503):
        assert response.status_code == status
        if status == 503:
            assert response.json()["detail"] == {"code": "llm_unavailable", "retryable": True}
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
            "code": "stream_interrupted", "message_id": first["message_id"]
        }
        memory.store_interaction.assert_not_awaited()
    else:
        assert json.loads(frames[1].removeprefix("data: ")) == {**first, "token": "Č"}
        assert frames[2:] == ["data: [DONE]"]
        memory.store_interaction.assert_awaited_once_with(
            clone_id="alucard", session_id="s", user_message="Hello",
            assistant_response="A\n\ndata: BČ",
        )


def test_stream_validation() -> None:
    """Reject invalid input before starting an event stream."""
    client = TestClient(app)
    assert client.post(URL, json={"message": " \u0000 "}).status_code == 422
    assert client.post(URL + "unknown", json={"message": "Hi"}).status_code == 404

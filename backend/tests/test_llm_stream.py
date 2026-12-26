"""Offline provider streaming tests."""

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import aclosing
from unittest.mock import patch

import httpx
import pytest

from app.llm_client import LLMRequestError, LLMUnavailableError, generate_stream
from tests.test_llm_router import _make_prompt_result, _router_settings

DONE = b"data: [DONE]\n\n"


def event(content: str | None = None) -> bytes:
    """Encode a delta with separate private reasoning."""
    delta = {"content": content, "reasoning_content": "private"}
    body = json.dumps({"choices": [{"delta": delta}]}, ensure_ascii=False)
    return f"data: {body}\r\n\r\n".encode()


class Wire(httpx.AsyncByteStream):
    """Fragment every byte and optionally stall after the first event."""

    def __init__(self, body: bytes, stall: bool = False) -> None:
        self.body = body
        self.stall = stall
        self.waiting = asyncio.Event()
        self.closed = False

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for byte in self.body:
            yield bytes([byte])
        if self.stall:
            self.waiting.set()
            await asyncio.Event().wait()

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "case", ["early", "cancel", "interrupt", "validation", "fallback", "empty"]
)
async def test_stream(case: str) -> None:
    """Check failover boundaries, incremental delivery and deterministic shutdown."""
    body = event() + event("<th") + event("ink>secret</thi") + event("nk>Č")
    first = Wire(body, case in ("early", "cancel"))
    if case in ("fallback", "empty"):
        first = Wire(event(" <reasoning>hidden") + (DONE if case == "empty" else b""))
    second = Wire(body + event("eský <THO") + event("UGHT>x</thought>text") + DONE)
    requests: list[httpx.Request] = []

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        assert json.loads(request.content)["stream"] is True
        if case == "validation":
            return httpx.Response(422)
        return httpx.Response(200, stream=first if len(requests) == 1 else second)

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with (
        patch("app.llm_client.httpx.AsyncClient", return_value=client),
        patch("app.llm_client.get_settings", return_value=_router_settings()),
    ):
        async with aclosing(
            generate_stream(_make_prompt_result(), clone_id="alucard")
        ) as stream:
            if case == "validation":
                with pytest.raises(LLMRequestError):
                    await anext(stream)
            elif case in ("fallback", "empty"):
                assert "".join([part.text async for part in stream]) == "Český text"
                assert second.closed
            else:
                assert (await asyncio.wait_for(anext(stream), 2)).text == "Č"
                assert not first.closed
                if case == "interrupt":
                    with pytest.raises(LLMUnavailableError):
                        await anext(stream)
                if case == "cancel":
                    task = asyncio.create_task(anext(stream))
                    await asyncio.wait_for(first.waiting.wait(), 2)
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                    assert first.closed
    assert client.is_closed
    assert first.closed or case == "validation"
    assert len(requests) == (2 if case in ("fallback", "empty") else 1)

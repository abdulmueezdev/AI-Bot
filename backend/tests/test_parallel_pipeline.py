"""Tests for concurrent gather, priority prompt trimming and JSON/SSE parity."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app.auth import AuthenticatedUser
from app.main import app
from app.memory_manager import ActiveFact, PrivateMemoryContext, ScoredEpisode
from app.orchestrator import _prepare
from app.prompt_builder import PersonaConfig, build_prompt
from app.temporal_guard import check_temporal_boundary
from app.vector_store import RetrievalResult
from tests.test_llm_stream import DONE, event

USER_A = "11111111-1111-1111-1111-111111111111"


@pytest.mark.asyncio
async def test_prepare_gathers_guard_rag_and_memory_concurrently() -> None:
    events: list[tuple[str, float]] = []
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")

    async def slow_rag(*args: Any, **kwargs: Any) -> list[RetrievalResult]:
        events.append(("rag_start", time.monotonic()))
        await asyncio.sleep(0.08)
        events.append(("rag_end", time.monotonic()))
        return [
            RetrievalResult(
                text="Court room text.",
                similarity=0.03,
                metadata={"source_file": "trial.md", "retrieval_mode": "hybrid_rrf"},
            )
        ]

    async def slow_memory(*args: Any, **kwargs: Any) -> PrivateMemoryContext:
        events.append(("mem_start", time.monotonic()))
        await asyncio.sleep(0.08)
        events.append(("mem_end", time.monotonic()))
        return PrivateMemoryContext(
            facts=(ActiveFact(id="f1", content="Likes coffee", confidence=0.9),),
            episodes=(
                ScoredEpisode(
                    id="e1",
                    content="Talked about Prague",
                    importance=6,
                    score=0.6,
                    recency_term=0.2,
                    importance_term=0.18,
                    similarity_term=0.22,
                ),
            ),
            relationship_state={"rapport": "warm"},
        )

    def timed_guard(text: str) -> Any:
        events.append(("guard", time.monotonic()))
        return check_temporal_boundary(text)

    mm = MagicMock()
    mm.load_private_context = AsyncMock(side_effect=slow_memory)

    with (
        patch("app.orchestrator.embed_query", new_callable=AsyncMock, return_value=[0.1] * 512),
        patch("app.orchestrator.vector_query", side_effect=slow_rag),
        patch("app.orchestrator.rerank_passages", new_callable=AsyncMock, side_effect=lambda q, c: c),
        patch("app.orchestrator.get_memory_manager", return_value=mm),
        patch("app.orchestrator.check_temporal_boundary", side_effect=timed_guard),
    ):
        chat = await _prepare("alucard", "What happened in Prague in 1984?", "s1", auth=auth_a)

    ev = dict(events)
    assert ev["rag_start"] < ev["mem_end"]
    assert ev["mem_start"] < ev["rag_end"]
    assert "guard" in ev
    gather_elapsed = max(ev["rag_end"], ev["mem_end"]) - min(ev["rag_start"], ev["mem_start"])
    assert gather_elapsed < 0.15, f"Expected concurrent gather, took {gather_elapsed:.3f}s"
    assert "[TEMPORAL_BOUNDARY:" in chat.prompt.system_prompt
    assert chat.prompt.citations == ("trial.md",)
    assert chat.memory_hits_count == 2


@patch("app.prompt_builder._load_persona")
def test_prompt_trims_lowest_priority_and_preserves_identity_cue_query(mock_load: Any) -> None:
    mock_load.return_value = PersonaConfig(
        system_prompt="You are Franz Kafka in Prague, 1924.", examples=""
    )
    chunks = [
        RetrievalResult(
            text="important passage " * 20,
            similarity=0.95,
            metadata={"source_file": "keep.md", "retrieval_mode": "reranked"},
        ),
        RetrievalResult(
            text="lower passage " * 600,
            similarity=0.20,
            metadata={"source_file": "drop.md", "retrieval_mode": "reranked"},
        ),
    ]
    result = build_prompt(
        "alucard",
        "Tell me about 1984?",
        chunks,
        active_facts=["Fact 1", "Fact 2"],
        episodic_summaries=["Ep 1"],
        history=[{"role": "user", "content": "old turn " * 200}],
        dialectic_context=["dialectic " * 200],
    )
    assert result.total_tokens <= 4000
    assert "Franz Kafka in Prague, 1924." in result.system_prompt
    assert "[TEMPORAL_BOUNDARY:" in result.system_prompt
    assert "Tell me about 1984?" in result.user_prompt
    assert "keep.md" in result.citations
    assert "drop.md" not in result.citations
    assert result.memory_hits_used == 3


@pytest.mark.parametrize("route", ["/chat/alucard", "/api/chat/stream/alucard"])
@pytest.mark.parametrize("message,expect_cue", [("July 1924 news?", True), ("Prague 1911?", False)])
def test_json_and_sse_parity_temporal_cue_and_single_extraction(
    route: str, message: str, expect_cue: bool
) -> None:
    captured_systems: list[str] = []
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    mm = MagicMock()
    mm.load_private_context = AsyncMock(
        return_value=PrivateMemoryContext(
            facts=(ActiveFact(id="f1", content="Likes Kafka letters", confidence=1.0),)
        )
    )
    mm.store_interaction = AsyncMock()

    def llm_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        captured_systems.append(payload["messages"][0]["content"])
        if payload.get("stream"):
            return httpx.Response(200, content=event("Letter reply.") + DONE)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "Letter reply."}}]}
        )

    with (
        patch("app.auth.verify_bearer_token", new_callable=AsyncMock, return_value=auth_a),
        patch("app.orchestrator.embed_query", new_callable=AsyncMock, return_value=[0.1] * 512),
        patch(
            "app.orchestrator.vector_query",
            new_callable=AsyncMock,
            return_value=[
                RetrievalResult(
                    text="Letter excerpt.",
                    similarity=0.03,
                    metadata={"source_file": "letters.md", "retrieval_mode": "hybrid_rrf"},
                )
            ],
        ),
        patch("app.orchestrator.rerank_passages", new_callable=AsyncMock, side_effect=lambda q, c: c),
        patch("app.orchestrator.get_memory_manager", return_value=mm),
        patch("app.orchestrator.record_completed_message"),
        patch(
            "app.llm_client.httpx.AsyncClient",
            return_value=httpx.AsyncClient(transport=httpx.MockTransport(llm_handler)),
        ),
    ):
        resp = TestClient(app).post(
            route,
            headers={"Authorization": "Bearer tok-a"},
            json={"message": message, "session_id": "s1"},
        )

    assert resp.status_code == 200
    assert ("[TEMPORAL_BOUNDARY:" in captured_systems[0]) is expect_cue
    mm.store_interaction.assert_awaited_once()
    if "stream" in route:
        first = json.loads(resp.text.split("\n\n")[0].removeprefix("data: "))
        assert first["citations"] == ["letters.md"]
        assert first["memory_hits_count"] == 1

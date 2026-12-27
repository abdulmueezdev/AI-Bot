"""Tests for the Cloudflare Workers AI stage-2 reranker."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import patch

import httpx
import pytest

from app.config import Settings
from app.reranker import rerank_passages
from app.vector_store import RetrievalResult


def _settings(*, account_id: str = "acct-1", token: str = "tok-1") -> Settings:
    return Settings(
        groq_api_key="g",
        openrouter_api_key="o",
        gemini_api_key="e",
        cloudflare_account_id=account_id,
        cloudflare_api_token=token,
    )


def _candidates(count: int) -> list[RetrievalResult]:
    return [
        RetrievalResult(
            text=f"Public passage {i}",
            similarity=1.0 / (60 + i + 1),
            metadata={
                "chunk_key": f"k/{i:02d}",
                "source_file": f"source_{i:02d}.md",
                "context_header": f"[Source: source_{i:02d}.md | Era: 1924]",
                "rrf_rank": i + 1,
                "retrieval_mode": "hybrid_rrf",
            },
        )
        for i in range(count)
    ]


@pytest.mark.asyncio
async def test_reranks_forty_candidates_and_filters_low_scores() -> None:
    pool = _candidates(40)
    captured: dict[str, Any] = {}

    def respond(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {
                    "response": [
                        {"id": 15, "score": -0.2},
                        {"id": 3, "score": 2.5},
                        {"id": 9, "score": 1.1},
                        {"id": 30, "score": 1.1},
                        {"id": 0, "score": 4.0},
                        {"id": 22, "score": 0.20},
                    ]
                },
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with (
        patch("app.reranker.get_settings", return_value=_settings()),
        patch("app.reranker.httpx.AsyncClient", return_value=client),
    ):
        results = await rerank_passages("court procedure", pool)

    assert captured["url"].endswith("/accounts/acct-1/ai/run/@cf/baai/bge-reranker-base")
    assert set(captured["body"].keys()) == {"query", "contexts", "top_k"}
    assert len(captured["body"]["contexts"]) == 40
    assert captured["body"]["top_k"] == 6
    assert [r.metadata["chunk_key"] for r in results] == [
        "k/00",
        "k/03",
        "k/09",
        "k/30",
        "k/22",
    ]
    assert [r.metadata["source_file"] for r in results] == [
        "source_00.md",
        "source_03.md",
        "source_09.md",
        "source_30.md",
        "source_22.md",
    ]
    assert [r.metadata["rerank_rank"] for r in results] == [1, 2, 3, 4, 5]
    assert all(r.metadata["retrieval_mode"] == "reranked" for r in results)


@pytest.mark.asyncio
async def test_excludes_private_candidates_from_outbound_payload() -> None:
    private_row = RetrievalResult(
        text="secret user memory",
        similarity=0.9,
        metadata={"user_id": "u-1", "source_file": "private"},
    )
    flagged_row = RetrievalResult(
        text="flagged note",
        similarity=0.8,
        metadata={"private": True, "source_file": "note"},
    )
    public_rows = _candidates(2)
    captured: dict[str, Any] = {}

    def respond(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "success": True,
                "result": {"response": [{"id": 1, "score": 3.0}, {"id": 0, "score": 1.0}]},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with (
        patch("app.reranker.get_settings", return_value=_settings()),
        patch("app.reranker.httpx.AsyncClient", return_value=client),
    ):
        results = await rerank_passages(
            "trial", [private_row, *public_rows, flagged_row]
        )

    serialized = json.dumps(captured["body"])
    assert "secret user memory" not in serialized
    assert "flagged note" not in serialized
    assert "user_id" not in serialized
    assert len(captured["body"]["contexts"]) == 2
    assert [r.metadata["chunk_key"] for r in results] == ["k/01", "k/00"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        {"success": True, "result": {"response": [{"id": 2, "score": 1.0}, {"id": 2, "score": 0.9}]}},
        {"success": True, "result": {"response": [{"id": 99, "score": 1.0}]}},
        {"success": True, "result": {"response": [{"id": True, "score": 1.0}]}},
        {"success": True, "result": {"response": [{"id": 0, "score": True}]}},
        {"success": True, "result": {"response": [{"id": 0, "score": float("nan")}]}},
        {"success": True, "result": {"response": []}},
        {"success": False, "result": {"response": [{"id": 0, "score": 1.0}]}},
    ],
)
async def test_malformed_ranks_retain_rrf_order(payload: dict[str, Any]) -> None:
    pool = _candidates(10)
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, text=json.dumps(payload))
        )
    )
    with (
        patch("app.reranker.get_settings", return_value=_settings()),
        patch("app.reranker.httpx.AsyncClient", return_value=client),
    ):
        results = await rerank_passages("passage", pool)

    assert [r.metadata["chunk_key"] for r in results] == [f"k/{i:02d}" for i in range(6)]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "handler",
    [
        lambda req: httpx.Response(429),
        lambda req: httpx.Response(500),
        lambda req: (_ for _ in ()).throw(httpx.TimeoutException("timeout")),
    ],
)
async def test_http_errors_and_timeouts_retain_rrf_order(handler: Any) -> None:
    pool = _candidates(8)
    pool[0] = RetrievalResult(text="Unrelated", metadata={}, similarity=0.033)
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    with (
        patch("app.reranker.get_settings", return_value=_settings()),
        patch("app.reranker.httpx.AsyncClient", return_value=client),
    ):
        results = await rerank_passages("passage", pool)

    assert [r.metadata["chunk_key"] for r in results] == [f"k/{i:02d}" for i in range(1, 7)]


@pytest.mark.asyncio
async def test_partial_scores_never_backfill_unscored_rows() -> None:
    pool = _candidates(3)

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"success": True, "result": {"response": [{"id": 2, "score": 2.0}]}},
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    with (
        patch("app.reranker.get_settings", return_value=_settings()),
        patch("app.reranker.httpx.AsyncClient", return_value=client),
    ):
        results = await rerank_passages("passage", pool)

    assert [r.metadata["chunk_key"] for r in results] == ["k/02"]
    assert await rerank_passages("query", []) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("account_id,token", [("", "tok"), ("acct", ""), ("", "")])
async def test_missing_credentials_make_zero_remote_calls(
    account_id: str, token: str
) -> None:
    pool = _candidates(10)
    with (
        patch(
            "app.reranker.get_settings",
            return_value=_settings(account_id=account_id, token=token),
        ),
        patch("app.reranker.httpx.AsyncClient") as client_cls,
    ):
        results = await rerank_passages("passage", pool)

    client_cls.assert_not_called()
    assert [r.metadata["chunk_key"] for r in results] == [f"k/{i:02d}" for i in range(6)]


@pytest.mark.asyncio
@pytest.mark.parametrize("minimum,expected", [(0.20, []), (0.19, ["k/01"])])
async def test_scored_results_respect_config_even_with_keyword_overlap(
    minimum: float, expected: list[str]
) -> None:
    settings = _settings()
    settings.reranker_min_score = minimum
    payload = {"success": True, "result": [{"id": 1, "score": 0.19}]}
    client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload))
    )
    with (
        patch("app.reranker.get_settings", return_value=settings),
        patch("app.reranker.httpx.AsyncClient", return_value=client),
    ):
        results = await rerank_passages("public passage", _candidates(3))
    assert [r.metadata["chunk_key"] for r in results] == expected

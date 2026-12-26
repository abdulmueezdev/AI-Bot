"""Tests for 30-day decay scoring, TTL filtering and request-local private reads."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from app.auth import AuthenticatedUser
from app.memory_manager import MemoryManager, PrivateMemoryContext, score_episode

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"
NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)


def _mock_db(
    tables: dict[str, list[dict[str, Any]]],
    *,
    fail: bool = False,
) -> MagicMock:
    client = MagicMock()

    def table(name: str) -> MagicMock:
        if fail:
            raise RuntimeError("transient db error")
        t = MagicMock()
        t.select.return_value = t
        t.is_.return_value = t
        t.gt.return_value = t
        t.execute.return_value = MagicMock(data=tables.get(name, []))
        return t

    client.table.side_effect = table
    return client


def test_score_episode_decay_math_and_ttl() -> None:
    vec = [1.0, 0.0, 0.0]
    day0 = score_episode(
        episode_id="d0",
        content="today",
        importance=10,
        last_accessed_at=NOW,
        now=NOW,
        query_embedding=vec,
        episode_embedding=vec,
    )
    day30 = score_episode(
        episode_id="d30",
        content="month",
        importance=10,
        last_accessed_at=NOW - timedelta(days=30),
        now=NOW,
        query_embedding=vec,
        episode_embedding=vec,
    )
    day60 = score_episode(
        episode_id="d60",
        content="two months",
        importance=10,
        last_accessed_at=NOW - timedelta(days=60),
        now=NOW,
        query_embedding=vec,
        episode_embedding=vec,
    )
    day90 = score_episode(
        episode_id="d90",
        content="expired boundary",
        importance=10,
        last_accessed_at=NOW - timedelta(days=90),
        now=NOW,
        query_embedding=vec,
        episode_embedding=vec,
    )
    day91 = score_episode(
        episode_id="d91",
        content="expired past",
        importance=10,
        last_accessed_at=NOW - timedelta(days=91),
        now=NOW,
        query_embedding=vec,
        episode_embedding=vec,
    )

    assert day0 is not None and day0.recency_term == pytest.approx(0.20, abs=1e-9)
    assert day0.importance_term == pytest.approx(0.30, abs=1e-9)
    assert day0.similarity_term == pytest.approx(0.50, abs=1e-9)
    assert day0.score == pytest.approx(1.00, abs=1e-9)

    assert day30 is not None and day30.recency_term == pytest.approx(0.10, abs=1e-9)
    assert day30.score == pytest.approx(0.90, abs=1e-9)

    assert day60 is not None and day60.recency_term == pytest.approx(0.05, abs=1e-9)
    assert day60.score == pytest.approx(0.85, abs=1e-9)

    assert day90 is None
    assert day91 is None


def test_score_episode_bounds_importance_and_similarity() -> None:
    low = score_episode(
        episode_id="low",
        content="low",
        importance=-5,
        last_accessed_at=NOW,
        now=NOW,
        query_embedding=[1.0, 0.0],
        episode_embedding=[1.0, 0.0, 0.0],
    )
    high = score_episode(
        episode_id="high",
        content="high",
        importance=99,
        last_accessed_at=NOW,
        now=NOW,
        query_embedding=None,
        episode_embedding=[1.0, 0.0],
    )
    assert low is not None and low.importance == 1
    assert low.importance_term == pytest.approx(0.03, abs=1e-9)
    assert low.similarity_term == 0.0
    assert high is not None and high.importance == 10
    assert high.importance_term == pytest.approx(0.30, abs=1e-9)
    assert high.similarity_term == 0.0


@pytest.mark.asyncio
async def test_load_private_context_filters_invalid_foreign_expired_and_ties() -> None:
    mm = MemoryManager()
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    db = _mock_db(
        {
            "user_memories": [
                {
                    "id": "m-old",
                    "user_id": USER_A,
                    "content": "valid old",
                    "confidence": 0.9,
                    "valid_from": "2026-11-01T00:00:00Z",
                    "valid_to": None,
                },
                {
                    "id": "m-new",
                    "user_id": USER_A,
                    "content": "valid new",
                    "confidence": 1.0,
                    "valid_from": "2026-12-01T00:00:00Z",
                    "valid_to": None,
                },
                {
                    "id": "m-inv",
                    "user_id": USER_A,
                    "content": "invalidated",
                    "confidence": 1.0,
                    "valid_from": "2026-12-01T00:00:00Z",
                    "valid_to": "2026-12-10T00:00:00Z",
                },
                {
                    "id": "m-for",
                    "user_id": USER_B,
                    "content": "foreign fact",
                    "confidence": 1.0,
                    "valid_from": "2026-12-10T00:00:00Z",
                    "valid_to": None,
                },
            ],
            "user_episodes": [
                {
                    "id": "ep-b",
                    "user_id": USER_A,
                    "content": "tie b",
                    "importance": 5,
                    "embedding": [1.0, 0.0],
                    "last_accessed_at": (NOW - timedelta(days=30)).isoformat(),
                },
                {
                    "id": "ep-a",
                    "user_id": USER_A,
                    "content": "tie a",
                    "importance": 5,
                    "embedding": [1.0, 0.0],
                    "last_accessed_at": (NOW - timedelta(days=30)).isoformat(),
                },
                {
                    "id": "ep-expired",
                    "user_id": USER_A,
                    "content": "expired episode",
                    "importance": 10,
                    "embedding": [1.0, 0.0],
                    "last_accessed_at": (NOW - timedelta(days=90)).isoformat(),
                },
                {
                    "id": "ep-foreign",
                    "user_id": USER_B,
                    "content": "foreign episode",
                    "importance": 10,
                    "embedding": [1.0, 0.0],
                    "last_accessed_at": NOW.isoformat(),
                },
            ],
            "user_relationship_state": [
                {"user_id": USER_B, "state": {"trust": 99}},
                {"user_id": USER_A, "state": {"rapport": "reserved", "turns": 4}},
            ],
        }
    )

    with patch("app.memory_manager.create_user_supabase_client", return_value=db):
        ctx = await mm.load_private_context(
            "alucard",
            "court",
            auth=auth_a,
            query_embedding=[1.0, 0.0],
            now=NOW,
        )

    assert [f.id for f in ctx.facts] == ["m-new", "m-old"]
    assert [e.id for e in ctx.episodes] == ["ep-a", "ep-b"]
    assert ctx.episodes[0].recency_term == pytest.approx(0.10, abs=1e-9)
    assert ctx.relationship_state == {"rapport": "reserved", "turns": 4}
    assert ctx.hits_count == 4

    ctx.relationship_state["rapport"] = "mutated"
    with patch("app.memory_manager.create_user_supabase_client", return_value=db):
        ctx2 = await mm.load_private_context(
            "alucard", "court", auth=auth_a, query_embedding=[1.0, 0.0], now=NOW
        )
    assert ctx2.relationship_state == {"rapport": "reserved", "turns": 4}

    with patch(
        "app.memory_manager.create_user_supabase_client",
        return_value=_mock_db({}),
    ):
        empty = await mm.load_private_context("alucard", "court", auth=auth_a, now=NOW)
    assert empty == PrivateMemoryContext()

    with patch(
        "app.memory_manager.create_user_supabase_client",
        return_value=_mock_db({}, fail=True),
    ):
        failed = await mm.load_private_context("alucard", "court", auth=auth_a, now=NOW)
    assert failed == PrivateMemoryContext()

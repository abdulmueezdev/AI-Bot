"""Tests for non-blocking post-reply memory extraction, retries and DLQ."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.auth import AuthenticatedUser
from app.llm_client import LLMResponse
from app.memory_extractor import MemoryExtractor
from app.memory_manager import MemoryManager

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"
FACT_1 = "33333333-3333-3333-3333-333333333333"
FACT_2 = "44444444-4444-4444-4444-444444444444"
MSG_1 = "55555555-5555-5555-5555-555555555555"
NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)


def _recording_db(active_rows: list[dict[str, Any]] | None = None) -> tuple[MagicMock, dict[str, list[Any]]]:
    calls: dict[str, list[Any]] = {"insert": [], "update": [], "upsert": []}
    client = MagicMock()

    def table(name: str) -> MagicMock:
        t = MagicMock()
        t.select.return_value = t
        t.is_.return_value = t
        t.eq.return_value = t

        def _insert(row: dict[str, Any]) -> MagicMock:
            calls["insert"].append((name, row))
            return t

        def _update(row: dict[str, Any]) -> MagicMock:
            calls["update"].append((name, row))
            return t

        def _upsert(row: dict[str, Any], **kwargs: Any) -> MagicMock:
            calls["upsert"].append((name, row))
            return t

        t.insert.side_effect = _insert
        t.update.side_effect = _update
        t.upsert.side_effect = _upsert

        if name == "user_memories":
            t.execute.return_value = MagicMock(data=active_rows or [])
        elif name == "user_episodes":
            t.execute.return_value = MagicMock(data=[])
        elif name == "user_relationship_state":
            t.execute.return_value = MagicMock(data=[])
        else:
            t.execute.return_value = MagicMock(data=[{}])
        return t

    client.table.side_effect = table
    return client, calls


def _mock_embed_sdk() -> MagicMock:
    sdk = MagicMock()
    emb = MagicMock()
    emb.values = [0.1] * 512
    resp = MagicMock()
    resp.embeddings = [emb]
    sdk.models.embed_content.return_value = resp
    return sdk


@pytest.mark.asyncio
async def test_add_update_invalidate_noop_episode_and_reflection() -> None:
    extractor = MemoryExtractor()
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    db, calls = _recording_db(
        active_rows=[
            {"id": FACT_1, "user_id": USER_A, "content": "Lives in Prague", "valid_to": None},
            {"id": FACT_2, "user_id": USER_A, "content": "Likes tea", "valid_to": None},
        ]
    )
    foreign_id = "99999999-9999-9999-9999-999999999999"
    plan = {
        "operations": [
            {"op": "NOOP"},
            {"op": "ADD", "content": "I read Schopenhauer.", "confidence": 0.9},
            {"op": "UPDATE", "target_id": FACT_1, "content": "I moved to Berlin.", "confidence": 0.95},
            {"op": "INVALIDATE", "target_id": FACT_2, "content": "I no longer like tea."},
            {"op": "INVALIDATE", "target_id": foreign_id},
        ],
        "episode": {"content": "Discussed moving cities", "importance": 8},
        "relationship_updates": {"rapport": "candid"},
    }
    llm_resp = LLMResponse(
        text=json.dumps(plan), model_used="m", provider="groq", tokens_used=10, latency_ms=1.0
    )

    with (
        patch("app.memory_extractor.create_user_supabase_client", return_value=db),
        patch("app.memory_extractor.generate", new_callable=AsyncMock, return_value=llm_resp),
        patch("app.embedder._get_client", return_value=_mock_embed_sdk()),
    ):
        task = extractor.schedule(
            auth=auth_a,
            clone_id="alucard",
            session_id="s1",
            user_message="I moved to Berlin. I read Schopenhauer. I no longer like tea.",
            assistant_response="A notable shift.",
            message_id=MSG_1,
            clock=lambda: NOW,
        )
        assert task is not None
        assert task in extractor.pending_tasks
        await task
        assert task not in extractor.pending_tasks

    mem_inserts = [row for tbl, row in calls["insert"] if tbl == "user_memories"]
    mem_updates = [row for tbl, row in calls["update"] if tbl == "user_memories"]
    ep_inserts = [row for tbl, row in calls["insert"] if tbl == "user_episodes"]
    rel_upserts = [row for tbl, row in calls["upsert"] if tbl == "user_relationship_state"]

    assert [r["content"] for r in mem_inserts] == ["I read Schopenhauer.", "I moved to Berlin."]
    assert all(len(json.loads(r["embedding"])) == 512 for r in mem_inserts)
    assert len(mem_updates) == 2
    assert all(r["valid_to"] == NOW.isoformat() for r in mem_updates)
    assert len(ep_inserts) == 1
    assert ep_inserts[0]["importance"] == 8
    assert len(rel_upserts) == 1
    assert rel_upserts[0]["state"]["rapport"] == "candid"
    assert rel_upserts[0]["state"]["last_reflection_message_id"] == MSG_1


@pytest.mark.asyncio
async def test_non_blocking_schedule_and_duplicate_deduplication() -> None:
    extractor = MemoryExtractor()
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    db, _ = _recording_db()
    gate = asyncio.Event()
    call_count = 0

    async def slow_generate(*args: Any, **kwargs: Any) -> LLMResponse:
        nonlocal call_count
        call_count += 1
        await gate.wait()
        return LLMResponse(
            text='{"operations":[{"op":"NOOP"}]}',
            model_used="m",
            provider="groq",
            tokens_used=1,
            latency_ms=1.0,
        )

    with (
        patch("app.memory_extractor.create_user_supabase_client", return_value=db),
        patch("app.memory_extractor.generate", side_effect=slow_generate),
    ):
        task1 = extractor.schedule(
            auth=auth_a,
            clone_id="alucard",
            session_id="s1",
            user_message="Hi",
            assistant_response="Hello",
            message_id=MSG_1,
        )
        task2 = extractor.schedule(
            auth=auth_a,
            clone_id="alucard",
            session_id="s1",
            user_message="Hi",
            assistant_response="Hello",
            message_id=MSG_1,
        )
        assert task1 is not None and not task1.done()
        assert task2 is None
        gate.set()
        await task1
        assert call_count == 1


@pytest.mark.asyncio
async def test_cancellation_does_not_write_dlq() -> None:
    extractor = MemoryExtractor()
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    db, calls = _recording_db()
    started = asyncio.Event()

    async def hang_generate(*args: Any, **kwargs: Any) -> LLMResponse:
        started.set()
        await asyncio.sleep(60)
        raise AssertionError("should have cancelled")

    with (
        patch("app.memory_extractor.create_user_supabase_client", return_value=db),
        patch("app.memory_extractor.generate", side_effect=hang_generate),
    ):
        task = extractor.schedule(
            auth=auth_a,
            clone_id="alucard",
            session_id="s1",
            user_message="Hi",
            assistant_response="Hello",
            message_id=MSG_1,
        )
        assert task is not None
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert [tbl for tbl, _ in calls["insert"]] == []


@pytest.mark.asyncio
async def test_persistent_failure_retries_three_times_then_writes_one_dlq() -> None:
    extractor = MemoryExtractor()
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    db, calls = _recording_db()
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    with (
        patch("app.memory_extractor.create_user_supabase_client", return_value=db),
        patch(
            "app.memory_extractor.generate",
            new_callable=AsyncMock,
            side_effect=RuntimeError("llm down"),
        ) as gen,
    ):
        task = extractor.schedule(
            auth=auth_a,
            clone_id="alucard",
            session_id="s1",
            user_message="Hi",
            assistant_response="Hello",
            message_id=MSG_1,
            sleep_fn=fake_sleep,
            clock=lambda: NOW,
        )
        assert task is not None
        await task

    assert gen.await_count == 4
    assert sleeps == [1.0, 2.0, 4.0]
    dlq_rows = [row for tbl, row in calls["insert"] if tbl == "memory_extraction_dlq"]
    assert len(dlq_rows) == 1
    assert dlq_rows[0]["user_id"] == USER_A
    assert dlq_rows[0]["message_id"] == MSG_1
    assert dlq_rows[0]["attempts"] == 4


@pytest.mark.asyncio
async def test_memory_manager_store_interaction_schedules_without_blocking() -> None:
    mm = MemoryManager()
    auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    db, _ = _recording_db()
    with (
        patch("app.memory_extractor.create_user_supabase_client", return_value=db),
        patch(
            "app.memory_extractor.generate",
            new_callable=AsyncMock,
            return_value=LLMResponse(
                text='{"operations":[{"op":"NOOP"}]}',
                model_used="m",
                provider="groq",
                tokens_used=1,
                latency_ms=1.0,
            ),
        ),
    ):
        await mm.store_interaction("alucard", "s1", "hi", "hello", auth=auth_a, message_id=MSG_1)
        tasks = list(mm.pending_extraction_tasks)
        assert len(tasks) == 1
        await asyncio.gather(*tasks)

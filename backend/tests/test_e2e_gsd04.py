"""End-to-end GSD-04 gate over HTTP with isolated PostgreSQL RLS verification."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from app.auth import AuthenticatedUser
from app.config import Settings
from app.main import app
from app.memory_manager import MemoryManager, score_episode
from app.vector_store import RetrievalResult
from tests.postgres import run_sql
from tests.test_llm_stream import DONE, event

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"
FACT_A = "33333333-3333-3333-3333-333333333333"
FACT_B = "44444444-4444-4444-4444-444444444444"
NOW = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)


class _IsolatedSupabase:
    """In-memory RLS-enforcing Supabase double mirroring migrations 001/002/005."""

    def __init__(self) -> None:
        self.user_memories: list[dict[str, Any]] = []
        self.user_episodes: list[dict[str, Any]] = []
        self.user_relationship_state: list[dict[str, Any]] = []
        self.chat_messages: list[dict[str, Any]] = []
        self.message_feedback: list[dict[str, Any]] = []
        self.memory_extraction_dlq: list[dict[str, Any]] = []

    def client_for(self, auth: AuthenticatedUser | None) -> MagicMock:
        db = self
        client = MagicMock()

        def table(name: str) -> _IsolatedTable:
            return _IsolatedTable(db, name, auth.user_id if auth else None)

        client.table.side_effect = table
        return client


class _IsolatedTable:
    def __init__(self, db: _IsolatedSupabase, name: str, uid: str | None) -> None:
        self._db = db
        self._name = name
        self._uid = uid
        self._op = "select"
        self._payload: dict[str, Any] | None = None
        self._eq: dict[str, Any] = {}
        self._is_null: list[str] = []
        self._gt: list[tuple[str, str]] = []

    def select(self, *args: Any, **kwargs: Any) -> _IsolatedTable:
        self._op = "select"
        return self

    def insert(self, payload: dict[str, Any]) -> _IsolatedTable:
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any], **kwargs: Any) -> _IsolatedTable:
        self._op = "update"
        self._payload = payload
        return self

    def upsert(self, payload: dict[str, Any], **kwargs: Any) -> _IsolatedTable:
        self._op = "upsert"
        self._payload = payload
        return self

    def delete(self) -> _IsolatedTable:
        self._op = "delete"
        return self

    def eq(self, key: str, value: Any) -> _IsolatedTable:
        self._eq[key] = value
        return self

    def is_(self, key: str, value: Any) -> _IsolatedTable:
        if value == "null":
            self._is_null.append(key)
        return self

    def gt(self, key: str, value: str) -> _IsolatedTable:
        self._gt.append((key, value))
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        if row.get("user_id") != self._uid:
            return False
        for k, v in self._eq.items():
            if str(row.get(k)) != str(v):
                return False
        for k in self._is_null:
            if row.get(k) is not None:
                return False
        for k, cutoff in self._gt:
            val = row.get(k)
            if not isinstance(val, str) or val <= cutoff:
                return False
        return True

    def execute(self) -> MagicMock:
        rows: list[dict[str, Any]] = getattr(self._db, self._name)
        if self._op == "select":
            return MagicMock(data=[dict(r) for r in rows if self._matches(r)])
        if self._op == "insert":
            assert self._payload is not None
            if self._name in {"chat_messages", "message_feedback"}:
                assert self._uid is None
                rows.append(dict(self._payload))
                return MagicMock(data=[dict(self._payload)])
            row = {
                "id": str(uuid.uuid4()),
                "created_at": NOW.isoformat(),
                "valid_to": None,
                **self._payload,
                "user_id": self._uid,
            }
            rows.append(row)
            return MagicMock(data=[dict(row)])
        if self._op == "update":
            assert self._payload is not None
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(self._payload)
                    updated.append(dict(r))
            return MagicMock(data=updated)
        if self._op == "upsert":
            assert self._payload is not None
            for r in rows:
                if r.get("user_id") == self._uid:
                    r.update(self._payload)
                    return MagicMock(data=[dict(r)])
            row = {**self._payload, "user_id": self._uid}
            rows.append(row)
            return MagicMock(data=[dict(row)])
        if self._op == "delete":
            kept, deleted = [], []
            for r in rows:
                if self._matches(r):
                    deleted.append(dict(r))
                else:
                    kept.append(r)
            setattr(self._db, self._name, kept)
            return MagicMock(data=deleted)
        raise AssertionError(self._op)


def _mock_embed_sdk() -> MagicMock:
    sdk = MagicMock()
    emb = MagicMock()
    emb.values = [0.2] * 512
    resp = MagicMock()
    resp.embeddings = [emb]
    sdk.models.embed_content.return_value = resp
    return sdk


@pytest.mark.asyncio
async def test_gsd04_http_e2e_recall_rerank_temporal_invalidation_delete_and_feedback() -> None:
    await exercise_chat()


async def exercise_chat(
    passage: str = "First public passage", reason: str = "revised"
) -> list[dict[str, Any]]:
    """Run both transports and return the isolated owner feedback for offline review."""
    db = _IsolatedSupabase()
    db.user_memories = [
        {
            "id": FACT_A,
            "user_id": USER_A,
            "content": "User A prefers winter in Prague",
            "confidence": 0.95,
            "valid_from": NOW.isoformat(),
            "valid_to": None,
        },
        {
            "id": FACT_B,
            "user_id": USER_B,
            "content": "User B secret anonymous note",
            "confidence": 1.0,
            "valid_from": NOW.isoformat(),
            "valid_to": None,
        },
    ]
    user_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a", is_anonymous=False)
    user_b = AuthenticatedUser(user_id=USER_B, access_token="tok-b", is_anonymous=True)
    mm = MemoryManager()
    captured_prompts: list[tuple[str, str]] = []
    reranker_429 = False

    candidates = [
        RetrievalResult(
            text=passage,
            similarity=0.032,
            metadata={
                "chunk_key": "k/0",
                "source_file": "first.md",
                "context_header": "[Source: first.md | Section: Prague]",
                "retrieval_mode": "hybrid_rrf",
            },
        ),
        RetrievalResult(
            text="Second public passage about Prague",
            similarity=0.031,
            metadata={"chunk_key": "k/1", "source_file": "second.md", "retrieval_mode": "hybrid_rrf"},
        ),
    ]

    async def fake_verify(token: str) -> AuthenticatedUser:
        if token == "tok-a":
            return user_a
        if token == "tok-b":
            return user_b
        from fastapi import HTTPException

        raise HTTPException(status_code=401, detail="Invalid or expired credentials.")

    cf_settings = Settings(
        groq_api_key="g",
        openrouter_api_key="o",
        gemini_api_key="e",
        cloudflare_account_id="acct",
        cloudflare_api_token="tok",
    )

    def routed_handler(request: httpx.Request) -> httpx.Response:
        if "/ai/run/" in request.url.path:
            if reranker_429:
                return httpx.Response(429)
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "result": {"response": [{"id": 1, "score": 4.2}, {"id": 0, "score": 1.0}]},
                },
            )
        payload = json.loads(request.content)
        system_msg = payload["messages"][0]["content"]
        user_msg = payload["messages"][1]["content"]
        if "Extract durable user memory updates" in system_msg:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "operations": [
                                            {
                                                "op": "INVALIDATE",
                                                "target_id": FACT_A,
                                                "content": "I no longer prefer winter in Prague.",
                                            }
                                        ],
                                        "episode": {"content": "Changed winter preference", "importance": 6},
                                    }
                                )
                            }
                        }
                    ]
                },
            )
        captured_prompts.append((system_msg, user_msg))
        if payload.get("stream"):
            return httpx.Response(200, content=event("A quiet letter.") + DONE)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "A quiet letter."}}]}
        )

    orig_async_client = httpx.AsyncClient

    def make_outbound_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        return orig_async_client(transport=httpx.MockTransport(routed_handler))

    async with orig_async_client(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        with (
            patch("app.auth.verify_bearer_token", side_effect=fake_verify),
            patch("app.embedder._get_client", return_value=_mock_embed_sdk()),
            patch("app.memory_manager.create_user_supabase_client", side_effect=db.client_for),
            patch("app.memory_extractor.create_user_supabase_client", side_effect=db.client_for),
            patch("app.owner_service.create_snapshot_client", return_value=db.client_for(None)),
            patch("app.owner_service.create_user_supabase_client", side_effect=db.client_for),
            patch("app.orchestrator.get_memory_manager", return_value=mm),
            patch("app.owner_service.get_memory_manager", return_value=mm),
            patch("app.orchestrator.vector_query", new_callable=AsyncMock, return_value=candidates),
            patch("app.reranker.get_settings", return_value=cf_settings),
            patch("httpx.AsyncClient", side_effect=make_outbound_client),
            patch("app.router.get_collection_count", new_callable=AsyncMock, return_value=2),
        ):
            assert (await client.get("/health")).status_code == 200
            assert (await client.get("/calendar/status/alucard")).status_code == 200
            assert (await client.post("/session/end/alucard/shared")).status_code == 401
            assert (
                await client.post(
                    "/session/end/alucard/shared", headers={"Authorization": "Bearer tok-a"}
                )
            ).status_code == 403

            sse_a = await client.post(
                "/api/chat/stream/alucard",
                headers={"Authorization": "Bearer tok-a"},
                json={
                    "message": "I no longer prefer winter in Prague. What happened in July 1924?",
                    "session_id": "shared",
                },
            )
            assert sse_a.status_code == 200
            first_a = json.loads(sse_a.text.split("\n\n")[0].removeprefix("data: "))
            msg_a = first_a["message_id"]
            assert first_a["citations"] == ["second.md", "first.md"]
            assert passage in captured_prompts[-1][1]
            assert first_a["memory_hits_count"] == 1
            assert "[TEMPORAL_BOUNDARY:" in captured_prompts[-1][0]
            assert "User A prefers winter in Prague" in captured_prompts[-1][1]
            assert "User B secret anonymous note" not in captured_prompts[-1][1]

            if mm.pending_extraction_tasks:
                await asyncio.gather(*list(mm.pending_extraction_tasks))

            inv_row = next(r for r in db.user_memories if r["id"] == FACT_A)
            assert inv_row["valid_to"] is not None
            assert len(db.user_episodes) == 1
            assert len(json.loads(db.user_episodes[0]["embedding"])) == 512

            assert (
                await client.get("/api/memories", headers={"Authorization": "Bearer tok-a"})
            ).json() == {"memories": [], "count": 0}

            reranker_429 = True
            sse_b = await client.post(
                "/api/chat/stream/alucard",
                headers={"Authorization": "Bearer tok-b"},
                json={"message": "Prague in 1911?", "session_id": "shared"},
            )
            assert sse_b.status_code == 200
            first_b = json.loads(sse_b.text.split("\n\n")[0].removeprefix("data: "))
            assert first_b["citations"] == ["first.md", "second.md"]
            assert "[TEMPORAL_BOUNDARY:" not in captured_prompts[-1][0]
            assert "User B secret anonymous note" in captured_prompts[-1][1]
            assert "User A prefers winter in Prague" not in captured_prompts[-1][1]

            assert (
                await client.post(
                    "/api/feedback",
                    headers={"Authorization": "Bearer tok-b"},
                    json={"message_id": msg_a, "rating": "down"},
                )
            ).status_code == 404
            assert (
                await client.post(
                    "/api/feedback",
                    headers={"Authorization": "Bearer tok-a"},
                    json={"message_id": msg_a, "rating": "up", "prompt_snapshot": "forged"},
                )
            ).status_code == 422
            before_vote = len(captured_prompts)
            fb1 = await client.post(
                "/api/feedback",
                headers={"Authorization": "Bearer tok-a"},
                json={"message_id": msg_a, "rating": "up"},
            )
            assert fb1.status_code == 200 and fb1.json()["updated"] is False
            vote = db.message_feedback[0]
            message = next(row for row in db.chat_messages if row["message_id"] == vote["message_id"])
            assert vote["user_id"] == message["user_id"] == USER_A
            for field in ("prompt_snapshot", "response_snapshot"):
                assert vote[field] == message[field]
            fb2 = await client.post(
                "/api/feedback",
                headers={"Authorization": "Bearer tok-a"},
                json={"message_id": msg_a, "rating": "down", "reason": reason},
            )
            assert len(captured_prompts) == before_vote
            assert fb2.status_code == 200 and fb2.json()["updated"] is True

            assert (
                await client.delete(
                    f"/api/memories/{FACT_B}", headers={"Authorization": "Bearer tok-a"}
                )
            ).status_code == 404
            assert (
                await client.delete(
                    f"/api/memories/{FACT_B}", headers={"Authorization": "Bearer tok-b"}
                )
            ).status_code == 200
            assert (
                await client.get("/api/memories", headers={"Authorization": "Bearer tok-b"})
            ).json() == {"memories": [], "count": 0}

            for probe, expected in [
                ("1925 event", True),
                ("1984 event", True),
                ("2099 event", True),
                ("June 1924 note", False),
                ("1924 note", False),
            ]:
                resp = await client.post(
                    "/chat/alucard",
                    json={"message": probe, "session_id": "shared"},
                )
                assert resp.status_code == 200
                assert ("[TEMPORAL_BOUNDARY:" in captured_prompts[-1][0]) is expected

            if mm.pending_extraction_tasks:
                await asyncio.gather(*list(mm.pending_extraction_tasks))

    d30 = score_episode(
        episode_id="30",
        content="ep",
        importance=5,
        last_accessed_at=NOW - timedelta(days=30),
        now=NOW,
    )
    d90 = score_episode(
        episode_id="90",
        content="ep",
        importance=5,
        last_accessed_at=NOW - timedelta(days=90),
        now=NOW,
    )
    assert d30 is not None and d30.recency_term == pytest.approx(0.10, abs=1e-9)
    assert d90 is None
    return db.message_feedback


def test_gsd04_real_postgres_rls_and_hybrid_rpc_gate() -> None:
    migrations = Path(__file__).parents[1] / "supabase/migrations"
    sql = "\n".join(
        (migrations / name).read_text(encoding="utf-8")
        for name in (
            "001_hybrid_rag_halfvec.sql",
            "002_four_tier_rls_memory.sql",
            "005_chat_message_records.sql",
        )
    )
    msg_id = "55555555-5555-5555-5555-555555555555"
    output = run_sql(
        f"""
        CREATE ROLE anon;
        CREATE ROLE authenticated;
        CREATE SCHEMA auth;
        GRANT USAGE ON SCHEMA auth TO authenticated;
        CREATE TABLE auth.users (id uuid PRIMARY KEY, is_anonymous boolean);
        INSERT INTO auth.users VALUES ('{USER_A}', false), ('{USER_B}', true);
        CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
            SELECT (current_setting('request.jwt.claims', true)::jsonb ->> 'sub')::uuid
        $$;
        {sql}
        INSERT INTO knowledge_chunks (chunk_key, domain, era_year, context_header, content, embedding)
        VALUES ('k1', 'kafka_canon', 1924, '[Source: Trial | Section: Ch 1]', 'court', array_fill(1::real, ARRAY[512]));
        SET ROLE anon;
        SELECT 'rpc', chunk_key FROM public.hybrid_search_kafka('court', array_fill(1::real, ARRAY[512])::extensions.halfvec(512), 40);
        SET ROLE authenticated;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        INSERT INTO user_memories (id, content) VALUES ('{FACT_A}', 'alpha');
        INSERT INTO chat_messages (message_id, clone_id, prompt_snapshot, response_snapshot)
        VALUES ('{msg_id}', 'alucard', 'p', 'r');
        UPDATE user_memories SET valid_to = now() WHERE id = '{FACT_A}';
        SET request.jwt.claims = '{{"sub":"{USER_B}","is_anonymous":true}}';
        INSERT INTO user_memories (id, content) VALUES ('{FACT_B}', 'beta');
        SELECT 'b_mem', count(*) FROM user_memories;
        SELECT 'b_msg', count(*) FROM chat_messages;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        SELECT 'a_active', count(*) FROM user_memories WHERE valid_to IS NULL;
        SELECT 'a_msg', count(*) FROM chat_messages;
        """
    ).splitlines()
    assert output == ["rpc|k1", "b_mem|1", "b_msg|0", "a_active|0", "a_msg|1"]

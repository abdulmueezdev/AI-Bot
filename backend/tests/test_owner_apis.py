"""Tests for owner memory management, feedback validation and migration 005 RLS."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.auth import AuthenticatedUser
from app.main import app
from tests.postgres import run_sql

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"
MEM_A = "33333333-3333-3333-3333-333333333333"
MEM_B = "44444444-4444-4444-4444-444444444444"
MSG_A = "55555555-5555-5555-5555-555555555555"
MSG_A_HEX = MSG_A.replace("-", "")
MSG_UNKNOWN = "66666666-6666-6666-6666-666666666666"


class _FakeDB:
    def __init__(self) -> None:
        self.user_memories: list[dict[str, Any]] = []
        self.chat_messages: list[dict[str, Any]] = []
        self.message_feedback: list[dict[str, Any]] = []

    def client_for(self, auth: AuthenticatedUser) -> MagicMock:
        db = self
        client = MagicMock()

        def table(name: str) -> MagicMock:
            return _FakeTable(db, name, auth.user_id)

        client.table.side_effect = table
        return client


class _FakeTable:
    def __init__(self, db: _FakeDB, name: str, uid: str) -> None:
        self._db = db
        self._name = name
        self._uid = uid
        self._filters: dict[str, Any] = {}
        self._is_null: list[str] = []
        self._op = "select"
        self._payload: dict[str, Any] | None = None

    def _rows(self) -> list[dict[str, Any]]:
        return getattr(self._db, self._name)

    def select(self, *args: Any, **kwargs: Any) -> _FakeTable:
        self._op = "select"
        return self

    def insert(self, payload: dict[str, Any]) -> _FakeTable:
        self._op = "insert"
        self._payload = payload
        return self

    def update(self, payload: dict[str, Any]) -> _FakeTable:
        self._op = "update"
        self._payload = payload
        return self

    def delete(self) -> _FakeTable:
        self._op = "delete"
        return self

    def eq(self, key: str, value: Any) -> _FakeTable:
        self._filters[key] = value
        return self

    def is_(self, key: str, value: Any) -> _FakeTable:
        if value == "null":
            self._is_null.append(key)
        return self

    def _matches(self, row: dict[str, Any]) -> bool:
        if row.get("user_id") != self._uid:
            return False
        for k, v in self._filters.items():
            if str(row.get(k)) != str(v):
                return False
        for k in self._is_null:
            if row.get(k) is not None:
                return False
        return True

    def execute(self) -> MagicMock:
        rows = self._rows()
        if self._op == "select":
            return MagicMock(data=[dict(r) for r in rows if self._matches(r)])
        if self._op == "insert":
            assert self._payload is not None
            row = {**self._payload, "created_at": "2026-12-26T12:00:00Z"}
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
        if self._op == "delete":
            kept = []
            deleted = []
            for r in rows:
                if self._matches(r):
                    deleted.append(dict(r))
                else:
                    kept.append(r)
            setattr(self._db, self._name, kept)
            return MagicMock(data=deleted)
        raise AssertionError(self._op)


def test_owner_endpoints_require_valid_bearer_and_reject_forged_headers() -> None:
    client = TestClient(app)
    assert client.get("/api/memories").status_code == 401
    assert client.delete(f"/api/memories/{MEM_A}").status_code == 401
    assert client.post("/api/feedback", json={"message_id": MSG_A, "rating": "up"}).status_code == 401

    assert (
        client.get("/api/memories", headers={"X-User-Id": USER_A}).status_code == 403
    )
    assert (
        client.delete(
            f"/api/memories/{MEM_A}",
            headers={"Authorization": "Bearer tok", "X-User-Id": USER_A},
        ).status_code
        == 403
    )


def test_list_and_delete_memories_strictly_isolated() -> None:
    db = _FakeDB()
    db.user_memories = [
        {"id": MEM_A, "user_id": USER_A, "content": "alpha fact", "confidence": 0.9, "valid_from": "2026-12-01T00:00:00Z", "valid_to": None},
        {"id": MEM_B, "user_id": USER_B, "content": "beta secret", "confidence": 1.0, "valid_from": "2026-12-01T00:00:00Z", "valid_to": None},
        {"id": "77777777-7777-7777-7777-777777777777", "user_id": USER_A, "content": "old", "confidence": 1.0, "valid_from": "2026-11-01T00:00:00Z", "valid_to": "2026-12-02T00:00:00Z"},
    ]
    user_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    user_b = AuthenticatedUser(user_id=USER_B, access_token="tok-b")

    def fake_verify(token: str) -> AuthenticatedUser:
        return user_a if token == "tok-a" else user_b

    with (
        patch("app.auth.verify_bearer_token", new_callable=AsyncMock, side_effect=fake_verify),
        patch("app.memory_manager.create_user_supabase_client", side_effect=db.client_for),
        patch("app.owner_service.create_user_supabase_client", side_effect=db.client_for),
    ):
        client = TestClient(app)
        resp = client.get("/api/memories", headers={"Authorization": "Bearer tok-a"})
        assert resp.status_code == 200
        body = resp.json()
        assert body["count"] == 1
        assert [m["id"] for m in body["memories"]] == [MEM_A]
        assert "beta secret" not in resp.text

        assert client.delete(f"/api/memories/{MEM_A}", headers={"Authorization": "Bearer tok-b"}).status_code == 404
        assert client.delete("/api/memories/not-a-uuid", headers={"Authorization": "Bearer tok-a"}).status_code == 422
        assert client.delete(f"/api/memories/{MEM_A}", headers={"Authorization": "Bearer tok-a"}).status_code == 200
        assert client.delete(f"/api/memories/{MEM_A}", headers={"Authorization": "Bearer tok-a"}).status_code == 404

        after = client.get("/api/memories", headers={"Authorization": "Bearer tok-a"})
        assert after.json() == {"memories": [], "count": 0}


def test_feedback_validates_provenance_updates_rating_and_hides_snapshots(
    caplog: pytest.LogCaptureFixture,
) -> None:
    db = _FakeDB()
    db.chat_messages = [
        {
            "user_id": USER_A,
            "message_id": MSG_A,
            "clone_id": "alucard",
            "prompt_snapshot": "SECRET_PROMPT_TEXT",
            "response_snapshot": "SECRET_RESPONSE_TEXT",
        }
    ]
    user_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
    user_b = AuthenticatedUser(user_id=USER_B, access_token="tok-b")

    def fake_verify(token: str) -> AuthenticatedUser:
        return user_a if token == "tok-a" else user_b

    caplog.set_level(logging.DEBUG)
    with (
        patch("app.auth.verify_bearer_token", new_callable=AsyncMock, side_effect=fake_verify),
        patch("app.owner_service.create_user_supabase_client", side_effect=db.client_for),
    ):
        client = TestClient(app)

        forged = client.post(
            "/api/feedback",
            headers={"Authorization": "Bearer tok-a"},
            json={
                "message_id": MSG_A,
                "rating": "up",
                "prompt_snapshot": "forged",
                "response_snapshot": "forged",
            },
        )
        assert forged.status_code == 422

        bad_rating = client.post(
            "/api/feedback",
            headers={"Authorization": "Bearer tok-a"},
            json={"message_id": MSG_A, "rating": "meh"},
        )
        assert bad_rating.status_code == 422

        overlong = client.post(
            "/api/feedback",
            headers={"Authorization": "Bearer tok-a"},
            json={"message_id": MSG_A, "rating": "down", "reason": "x" * 501},
        )
        assert overlong.status_code == 422

        foreign = client.post(
            "/api/feedback",
            headers={"Authorization": "Bearer tok-b"},
            json={"message_id": MSG_A, "rating": "down"},
        )
        assert foreign.status_code == 404

        unknown = client.post(
            "/api/feedback",
            headers={"Authorization": "Bearer tok-a"},
            json={"message_id": MSG_UNKNOWN, "rating": "up"},
        )
        assert unknown.status_code == 404

        first = client.post(
            "/api/feedback",
            headers={"Authorization": "Bearer tok-a"},
            json={"message_id": MSG_A_HEX, "rating": "up", "reason": "accurate"},
        )
        assert first.status_code == 200
        assert first.json()["updated"] is False
        assert first.json()["rating"] == "up"
        assert "SECRET_PROMPT_TEXT" not in first.text
        assert "SECRET_RESPONSE_TEXT" not in first.text

        repeat = client.post(
            "/api/feedback",
            headers={"Authorization": "Bearer tok-a"},
            json={"message_id": MSG_A, "rating": "down", "reason": "too modern"},
        )
        assert repeat.status_code == 200
        assert repeat.json()["updated"] is True
        assert repeat.json()["rating"] == "down"
        assert repeat.json()["reason"] == "too modern"
        assert len(db.message_feedback) == 1
        assert db.message_feedback[0]["prompt_snapshot"] == "SECRET_PROMPT_TEXT"
        assert db.message_feedback[0]["response_snapshot"] == "SECRET_RESPONSE_TEXT"

    assert "SECRET_PROMPT_TEXT" not in caplog.text
    assert "SECRET_RESPONSE_TEXT" not in caplog.text


def test_migration_005_chat_messages_rls_and_immutability() -> None:
    migrations = Path(__file__).parents[1] / "supabase/migrations"
    sql = "\n".join(
        (migrations / name).read_text(encoding="utf-8")
        for name in (
            "001_hybrid_rag_halfvec.sql",
            "002_four_tier_rls_memory.sql",
            "005_chat_message_records.sql",
        )
    )
    mig005 = (migrations / "005_chat_message_records.sql").read_text(encoding="utf-8")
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
        {mig005}
        SET ROLE authenticated;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        INSERT INTO chat_messages (message_id, clone_id, prompt_snapshot, response_snapshot)
        VALUES ('{MSG_A}', 'alucard', 'hi', 'hello');
        DO $$
        BEGIN
            BEGIN
                UPDATE chat_messages SET response_snapshot = 'tampered';
                RAISE EXCEPTION 'update allowed';
            EXCEPTION WHEN insufficient_privilege THEN NULL;
            END;
            BEGIN
                DELETE FROM chat_messages;
                RAISE EXCEPTION 'delete allowed';
            EXCEPTION WHEN insufficient_privilege THEN NULL;
            END;
        END $$;
        SET request.jwt.claims = '{{"sub":"{USER_B}","is_anonymous":true}}';
        SELECT 'b_count', count(*) FROM chat_messages;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        SELECT 'a_count', count(*) FROM chat_messages;
        """
    ).splitlines()
    assert output == ["b_count|0", "a_count|1"]

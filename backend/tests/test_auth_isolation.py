"""Tests for request-scoped Supabase JWT verification and private data isolation."""

from __future__ import annotations

import asyncio
import base64
import json
import time
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app import auth, vector_store
from app.auth import AuthenticatedUser, create_user_supabase_client
from app.main import app
from app.memory_manager import MemoryManager
from app.orchestrator import handle_chat
from tests.postgres import run_sql
from tests.test_llm_stream import DONE, event

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"


def _make_jwt(sub: str, *, exp_offset: int = 3600, is_anonymous: bool = False) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').rstrip(b"=").decode()
    payload = json.dumps(
        {"sub": sub, "exp": int(time.time()) + exp_offset, "is_anonymous": is_anonymous}
    ).encode()
    body = base64.urlsafe_b64encode(payload).rstrip(b"=").decode()
    return f"{header}.{body}.sig"


def _supabase_table_client(rows_by_table: dict[str, list[dict[str, Any]]]) -> MagicMock:
    client = MagicMock()

    def table(name: str) -> MagicMock:
        t = MagicMock()
        t.select.return_value = t
        t.is_.return_value = t
        t.execute.return_value = MagicMock(data=rows_by_table.get(name, []))
        return t

    client.table.side_effect = table
    return client


@pytest.mark.parametrize(
    "header",
    [
        "Basic abc",
        "Bearer",
        "Bearer a b",
        "Bearer bad\r\ntoken",
        "Token xyz",
    ],
)
@pytest.mark.parametrize(
    "path",
    ["/chat/alucard", "/api/chat/stream/alucard", "/session/end/alucard/sess-1"],
)
def test_malformed_authorization_rejected_401(header: str, path: str) -> None:
    body = None if path.startswith("/session/") else {"message": "Hello"}
    with patch("app.orchestrator.embed_query") as embed:
        resp = TestClient(app).post(path, headers={"Authorization": header}, json=body)
    assert resp.status_code == 401
    embed.assert_not_called()


@pytest.mark.parametrize(
    "path",
    ["/chat/alucard", "/api/chat/stream/alucard", "/session/end/alucard/sess-1"],
)
def test_invalid_and_expired_bearer_rejected_401(path: str) -> None:
    body = None if path.startswith("/session/") else {"message": "Hello"}
    expired = _make_jwt(USER_A, exp_offset=-60)
    with patch("app.orchestrator.embed_query") as embed:
        with patch("app.auth.httpx.AsyncClient") as client_cls:
            resp_exp = TestClient(app).post(
                path, headers={"Authorization": f"Bearer {expired}"}, json=body
            )
        assert resp_exp.status_code == 401
        client_cls.assert_not_called()

        mock_client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda req: httpx.Response(401))
        )
        with patch("app.auth.httpx.AsyncClient", return_value=mock_client):
            resp_bad = TestClient(app).post(
                path, headers={"Authorization": "Bearer invalid-token"}, json=body
            )
        assert resp_bad.status_code == 401
    embed.assert_not_called()


def test_sub_mismatch_and_forged_identity_rejected() -> None:
    mismatched = _make_jwt(USER_B)
    mock_client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"id": USER_A, "is_anonymous": False})
        )
    )
    with patch("app.auth.httpx.AsyncClient", return_value=mock_client):
        resp = TestClient(app).post(
            "/chat/alucard",
            headers={"Authorization": f"Bearer {mismatched}"},
            json={"message": "Hello"},
        )
    assert resp.status_code == 401

    resp_hdr = TestClient(app).post(
        "/chat/alucard",
        headers={"X-User-Id": USER_A},
        json={"message": "Hello"},
    )
    assert resp_hdr.status_code == 403

    resp_body = TestClient(app).post(
        "/chat/alucard",
        json={"message": "Hello", "user_id": USER_A},
    )
    assert resp_body.status_code == 422


def test_session_end_denied_without_and_with_valid_bearer() -> None:
    client = TestClient(app)
    assert client.post("/session/end/alucard/shared").status_code == 401

    token = _make_jwt(USER_A)
    mock_http = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"id": USER_A, "is_anonymous": False})
        )
    )
    with patch("app.auth.httpx.AsyncClient", return_value=mock_http):
        resp = client.post(
            "/session/end/alucard/shared",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 403


def test_missing_bearer_chat_is_stateless_no_private_reads_or_writes() -> None:
    prose = "Ordinary clerk reply."

    def respond_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": prose}}]},
        )

    def respond_sse(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=event(prose) + DONE)

    with (
        patch("app.auth.verify_bearer_token") as verify,
        patch("app.auth.create_user_supabase_client") as mk_client,
        patch("app.orchestrator.get_memory_manager") as get_mm,
        patch("app.orchestrator.embed_query", new_callable=AsyncMock, return_value=[0.1] * 512),
        patch("app.orchestrator.vector_query", new_callable=AsyncMock, return_value=[]),
    ):
        with patch(
            "app.llm_client.httpx.AsyncClient",
            return_value=httpx.AsyncClient(transport=httpx.MockTransport(respond_json)),
        ):
            resp_json = TestClient(app).post(
                "/chat/alucard", json={"message": "Hi", "session_id": "s"}
            )
        assert resp_json.status_code == 200
        assert resp_json.json()["response"] == prose

        with patch(
            "app.llm_client.httpx.AsyncClient",
            return_value=httpx.AsyncClient(transport=httpx.MockTransport(respond_sse)),
        ):
            resp_sse = TestClient(app).post(
                "/api/chat/stream/alucard", json={"message": "Hi", "session_id": "s"}
            )
        assert resp_sse.status_code == 200
        first = json.loads(resp_sse.text.split("\n\n")[0].removeprefix("data: "))
        assert first["memory_hits_count"] == 0

    verify.assert_not_called()
    mk_client.assert_not_called()
    get_mm.assert_not_called()


def test_anonymous_signin_jwt_uses_request_scoped_anon_key_client() -> None:
    anon_token = _make_jwt(USER_B, is_anonymous=True)
    auth_user = AuthenticatedUser(user_id=USER_B, access_token=anon_token, is_anonymous=True)
    client = create_user_supabase_client(auth_user)
    headers = {k.lower(): v for k, v in client.postgrest.session.headers.items()}
    assert headers["authorization"] == f"Bearer {anon_token}"
    assert headers["apikey"] == "test-supabase-anon-key"
    assert vector_store._client is None

    user_db = _supabase_table_client(
        {
            "user_memories": [{"id": "m1", "user_id": USER_B, "content": "anon fact"}],
            "user_episodes": [],
        }
    )

    def route_http(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/v1/user"):
            return httpx.Response(200, json={"id": USER_B, "is_anonymous": True})
        return httpx.Response(200, content=event("Noted.") + DONE)

    orig_async_client = httpx.AsyncClient

    def make_client(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        return orig_async_client(transport=httpx.MockTransport(route_http))

    with (
        patch("app.auth.httpx.AsyncClient", side_effect=make_client),
        patch("app.memory_manager.create_user_supabase_client", return_value=user_db) as mk_client,
        patch("app.orchestrator.embed_query", new_callable=AsyncMock, return_value=[0.1] * 512),
        patch("app.orchestrator.vector_query", new_callable=AsyncMock, return_value=[]),
    ):
        resp = TestClient(app).post(
            "/api/chat/stream/alucard",
            headers={"Authorization": f"Bearer {anon_token}"},
            json={"message": "Hello", "session_id": "shared"},
        )
    assert resp.status_code == 200
    first = json.loads(resp.text.split("\n\n")[0].removeprefix("data: "))
    assert first["memory_hits_count"] == 1
    assert mk_client.call_args.args[0].user_id == USER_B
    assert mk_client.call_args.args[0].is_anonymous is True
    assert vector_store._client is None


@pytest.mark.asyncio
async def test_concurrent_identities_sharing_session_id_are_isolated() -> None:
    tok_a = _make_jwt(USER_A, is_anonymous=False)
    tok_b = _make_jwt(USER_B, is_anonymous=True)
    user_a = AuthenticatedUser(user_id=USER_A, access_token=tok_a, is_anonymous=False)
    user_b = AuthenticatedUser(user_id=USER_B, access_token=tok_b, is_anonymous=True)

    seen_tokens: list[str] = []
    prompts_by_user: dict[str, str] = {}

    def fake_create_client(subject: AuthenticatedUser) -> MagicMock:
        seen_tokens.append(subject.access_token)
        if subject.user_id == USER_A:
            return _supabase_table_client(
                {
                    "user_memories": [{"id": "ma", "user_id": USER_A, "content": "SECRET_ALPHA"}],
                    "user_episodes": [],
                }
            )
        return _supabase_table_client(
            {
                "user_memories": [{"id": "mb", "user_id": USER_B, "content": "SECRET_BETA"}],
                "user_episodes": [],
            }
        )

    async def fake_generate(prompt: Any, *, clone_id: str, session_id: str) -> Any:
        await asyncio.sleep(0.01)
        prompts_by_user[
            "a" if "SECRET_ALPHA" in prompt.user_prompt else "b"
        ] = prompt.user_prompt
        from app.llm_client import LLMResponse

        return LLMResponse(
            text="Reply.",
            model_used="test",
            provider="groq",
            tokens_used=10,
            latency_ms=1.0,
        )

    with (
        patch("app.memory_manager.create_user_supabase_client", side_effect=fake_create_client),
        patch("app.orchestrator.embed_query", new_callable=AsyncMock, return_value=[0.1] * 512),
        patch("app.orchestrator.vector_query", new_callable=AsyncMock, return_value=[]),
        patch("app.orchestrator.generate", side_effect=fake_generate),
    ):
        await asyncio.gather(
            handle_chat("alucard", "Recall my note", "shared-session", auth=user_a),
            handle_chat("alucard", "Recall my note", "shared-session", auth=user_b),
        )

    assert set(seen_tokens) == {tok_a, tok_b}
    assert "SECRET_ALPHA" in prompts_by_user["a"]
    assert "SECRET_BETA" not in prompts_by_user["a"]
    assert "SECRET_BETA" in prompts_by_user["b"]
    assert "SECRET_ALPHA" not in prompts_by_user["b"]
    assert vector_store._client is None


@pytest.mark.asyncio
async def test_memory_manager_rejects_subject_mismatch_and_flush() -> None:
    mm = MemoryManager()
    user_a = AuthenticatedUser(user_id=USER_A, access_token=_make_jwt(USER_A))
    with pytest.raises(PermissionError):
        await mm.get_active_memories(auth=None)
    with pytest.raises(PermissionError):
        await mm.get_active_memories(auth=user_a, expected_user_id=USER_B)
    with pytest.raises(PermissionError):
        await mm.store_interaction("alucard", "s", "hi", "hello", auth=None)
    with pytest.raises(PermissionError):
        await mm.flush_session("alucard", "s", auth=user_a)
    assert auth.assert_subject_match(user_a, USER_A) == user_a


def test_postgres_rls_isolates_normal_and_anonymous_jwt_subjects() -> None:
    migrations_dir = Path(__file__).parents[1] / "supabase/migrations"
    sql_migrations = "\n".join(
        (migrations_dir / name).read_text(encoding="utf-8")
        for name in ("001_hybrid_rag_halfvec.sql", "002_four_tier_rls_memory.sql")
    )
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
        {sql_migrations}
        SET ROLE authenticated;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        INSERT INTO user_memories (content) VALUES ('alpha_fact');
        INSERT INTO user_episodes (content, importance) VALUES ('alpha_ep', 7);
        SET request.jwt.claims = '{{"sub":"{USER_B}","is_anonymous":true}}';
        INSERT INTO user_memories (content) VALUES ('beta_fact');
        INSERT INTO user_episodes (content, importance) VALUES ('beta_ep', 5);
        SELECT 'b_mem', count(*), min(content) FROM user_memories;
        SELECT 'b_ep', count(*), min(content) FROM user_episodes;
        SET request.jwt.claims = '{{"sub":"{USER_A}","is_anonymous":false}}';
        SELECT 'a_mem', count(*), min(content) FROM user_memories;
        SELECT 'a_ep', count(*), min(content) FROM user_episodes;
        """
    ).splitlines()
    assert output == [
        "b_mem|1|beta_fact",
        "b_ep|1|beta_ep",
        "a_mem|1|alpha_fact",
        "a_ep|1|alpha_ep",
    ]

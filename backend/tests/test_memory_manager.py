"""Tests for the JWT-scoped MemoryManager after disabling global buffers."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.auth import AuthenticatedUser
from app.memory_manager import MemoryManager

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"


@pytest.mark.asyncio
class TestGlobalBuffersDisabled:
    async def test_session_context_always_empty_and_no_global_state(self) -> None:
        mm = MemoryManager()
        assert not hasattr(mm, "_sessions")
        assert await mm.get_session_context("alucard", "sess1") == []
        assert mm._check_session_timeout("alucard", "sess1") is False

    async def test_shared_recall_returns_empty_without_auth(self) -> None:
        mm = MemoryManager()
        assert await mm.get_episodic_context("alucard", "test query") == []
        assert await mm.get_entity_context("alucard", "test query") == []
        assert await mm.get_dialectic_context("alucard", "kafka") == []

    async def test_store_interaction_and_flush_require_isolation(self) -> None:
        mm = MemoryManager()
        with pytest.raises(PermissionError):
            await mm.store_interaction("alucard", "s1", "hi", "hello")
        with pytest.raises(PermissionError):
            await mm.flush_session("alucard", "s1")

    async def test_authenticated_reads_filter_to_subject(self) -> None:
        mm = MemoryManager()
        auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
        mock_db = MagicMock()
        mock_table = MagicMock()
        mock_table.select.return_value = mock_table
        mock_table.is_.return_value = mock_table
        mock_table.gt.return_value = mock_table
        mock_table.execute.side_effect = [
            MagicMock(
                data=[
                    {"id": "1", "user_id": USER_A, "content": "own fact"},
                    {"id": "2", "user_id": USER_B, "content": "foreign fact"},
                ]
            ),
            MagicMock(
                data=[
                    {
                        "id": "e1",
                        "user_id": USER_A,
                        "content": "own episode",
                        "importance": 5,
                        "last_accessed_at": "2026-12-25T00:00:00Z",
                    },
                    {
                        "id": "e2",
                        "user_id": USER_B,
                        "content": "foreign episode",
                        "importance": 5,
                        "last_accessed_at": "2026-12-25T00:00:00Z",
                    },
                ]
            ),
        ]
        mock_db.table.return_value = mock_table

        with patch("app.memory_manager.create_user_supabase_client", return_value=mock_db):
            memories = await mm.get_active_memories(auth=auth_a)
            episodes = await mm.get_episodic_context("alucard", "q", auth=auth_a)

        assert [m["content"] for m in memories] == ["own fact"]
        assert episodes == ["own episode"]

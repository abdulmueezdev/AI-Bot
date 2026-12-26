"""Additional RLS and subject-enforcement tests for MemoryManager."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from app.auth import AuthenticatedUser
from app.memory_manager import MemoryManager

USER_A = "11111111-1111-1111-1111-111111111111"
USER_B = "22222222-2222-2222-2222-222222222222"


@pytest.mark.asyncio
class TestMemoryManagerRLS:
    async def test_active_memories_read_failure_returns_empty(self) -> None:
        mm = MemoryManager()
        auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
        mock_db = MagicMock()
        mock_db.table.side_effect = RuntimeError("db down")

        with patch("app.memory_manager.create_user_supabase_client", return_value=mock_db):
            assert await mm.get_active_memories(auth=auth_a) == []
            assert await mm.get_episodic_context("alucard", "q", auth=auth_a) == []

    async def test_subject_mismatch_raises_permission_error(self) -> None:
        mm = MemoryManager()
        auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
        with pytest.raises(PermissionError):
            await mm.get_active_memories(auth=auth_a, expected_user_id=USER_B)
        with pytest.raises(PermissionError):
            await mm.get_episodic_context(
                "alucard", "q", auth=auth_a, expected_user_id=USER_B
            )
        with pytest.raises(PermissionError):
            await mm.store_interaction(
                "alucard", "s", "u", "a", auth=auth_a, expected_user_id=USER_B
            )

    async def test_store_interaction_accepts_verified_subject_without_global_cache(
        self,
    ) -> None:
        mm = MemoryManager()
        auth_a = AuthenticatedUser(user_id=USER_A, access_token="tok-a")
        await mm.store_interaction("alucard", "s1", "hello", "world", auth=auth_a)
        assert await mm.get_session_context("alucard", "s1", auth=auth_a) == []

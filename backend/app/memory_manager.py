"""Request-scoped RLS memory manager.

Disables process-global session buffers and legacy shared recall tables.
All private reads require a verified Supabase AuthenticatedUser and run
through a fresh caller-scoped public-key client so RLS enforces ownership.
"""

from __future__ import annotations

from typing import Any

import structlog
from supabase import Client

from app.auth import (
    AuthenticatedUser,
    assert_subject_match,
    create_user_supabase_client,
)

logger = structlog.get_logger(__name__)

OPPOSITES_MAP: dict[str, list[str]] = {
    "nietzsche": ["marcus_aurelius", "socrates"],
    "stoicism": ["existentialism"],
    "kafka": ["nietzsche", "dostoevsky"],
}


class MemoryManager:
    """Stateless coordinator for JWT-scoped private memory operations."""

    def _user_client(self, auth: AuthenticatedUser) -> Client:
        return create_user_supabase_client(auth)

    async def store_interaction(
        self,
        clone_id: str,
        session_id: str,
        user_message: str,
        assistant_response: str,
        *,
        auth: AuthenticatedUser | None = None,
        expected_user_id: str | None = None,
    ) -> None:
        """Require a verified subject; extraction lands in TASK-27."""
        subject = assert_subject_match(auth, expected_user_id)
        logger.debug(
            "interaction_verified",
            clone_id=clone_id,
            user_id=subject.user_id,
        )

    async def get_session_context(
        self,
        clone_id: str,
        session_id: str,
        *,
        auth: AuthenticatedUser | None = None,
    ) -> list[dict[str, str]]:
        """Process-global session buffers are disabled."""
        return []

    def _check_session_timeout(self, clone_id: str, session_id: str) -> bool:
        """Session-timeout flushing is disabled."""
        return False

    async def flush_session(
        self,
        clone_id: str,
        session_id: str,
        *,
        auth: AuthenticatedUser | None = None,
    ) -> str | None:
        """Reject session-based memory flush."""
        raise PermissionError("Session-based memory flush is disabled.")

    async def get_active_memories(
        self,
        *,
        auth: AuthenticatedUser | None,
        expected_user_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Read active user_memories rows scoped to the verified JWT subject."""
        subject = assert_subject_match(auth, expected_user_id)
        client = self._user_client(subject)
        try:
            response = (
                client.table("user_memories")
                .select("id, user_id, content, confidence, valid_from")
                .is_("valid_to", "null")
                .execute()
            )
        except Exception as exc:
            logger.warning(
                "active_memories_read_failed",
                user_id=subject.user_id,
                error_type=type(exc).__name__,
            )
            return []

        return [
            row
            for row in (response.data or [])
            if isinstance(row, dict)
            and row.get("user_id") in (None, subject.user_id)
            and isinstance(row.get("content"), str)
        ]

    async def get_episodic_context(
        self,
        clone_id: str,
        query: str,
        *,
        auth: AuthenticatedUser | None = None,
        expected_user_id: str | None = None,
    ) -> list[str]:
        """Read caller-owned user_episodes; return empty when unauthenticated."""
        if auth is None:
            return []
        subject = assert_subject_match(auth, expected_user_id)
        client = self._user_client(subject)
        try:
            response = (
                client.table("user_episodes")
                .select("id, user_id, content, importance, created_at, last_accessed_at")
                .execute()
            )
        except Exception as exc:
            logger.warning(
                "episodic_context_read_failed",
                clone_id=clone_id,
                user_id=subject.user_id,
                error_type=type(exc).__name__,
            )
            return []

        return [
            row["content"]
            for row in (response.data or [])
            if isinstance(row, dict)
            and row.get("user_id") in (None, subject.user_id)
            and isinstance(row.get("content"), str)
        ]

    async def get_entity_context(
        self,
        clone_id: str,
        query: str,
        *,
        auth: AuthenticatedUser | None = None,
    ) -> list[dict[str, str]]:
        """Legacy shared entity_memory recall is disabled."""
        return []

    async def get_dialectic_context(
        self,
        clone_id: str,
        query: str,
        *,
        auth: AuthenticatedUser | None = None,
    ) -> list[str]:
        """Legacy shared dialectic recall is disabled."""
        return []


_memory_manager: MemoryManager | None = None


def get_memory_manager() -> MemoryManager:
    """Return the stateless MemoryManager singleton."""
    global _memory_manager
    if _memory_manager is None:
        _memory_manager = MemoryManager()
    return _memory_manager

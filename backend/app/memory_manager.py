"""Request-scoped RLS memory manager.

Disables process-global session buffers and legacy shared recall tables.
All private reads require a verified Supabase AuthenticatedUser and run
through a fresh caller-scoped public-key client so RLS enforces ownership.
"""

from __future__ import annotations

import asyncio
import copy
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

import structlog
from supabase import Client

from app.auth import (
    AuthenticatedUser,
    assert_subject_match,
    create_user_supabase_client,
)
from app.memory_extractor import MemoryExtractor

logger = structlog.get_logger(__name__)

EPISODE_TTL_DAYS = 90
EPISODE_HALF_LIFE_DAYS = 30.0
EPISODE_TOP_K = 5

OPPOSITES_MAP: dict[str, list[str]] = {
    "nietzsche": ["marcus_aurelius", "socrates"],
    "stoicism": ["existentialism"],
    "kafka": ["nietzsche", "dostoevsky"],
}


@dataclass(frozen=True)
class ActiveFact:
    id: str
    content: str
    confidence: float
    valid_from: str | None = None


@dataclass(frozen=True)
class ScoredEpisode:
    id: str
    content: str
    importance: int
    score: float
    recency_term: float
    importance_term: float
    similarity_term: float
    last_accessed_at: str | None = None


@dataclass(frozen=True)
class PrivateMemoryContext:
    facts: tuple[ActiveFact, ...] = ()
    episodes: tuple[ScoredEpisode, ...] = ()
    relationship_state: dict[str, Any] = field(default_factory=dict)

    @property
    def hits_count(self) -> int:
        return len(self.facts) + len(self.episodes)


def _parse_timestamp(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _parse_embedding(value: Any) -> list[float] | None:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if not isinstance(value, (list, tuple)) or not value:
        return None
    vector: list[float] = []
    for item in value:
        if (
            not isinstance(item, (int, float))
            or isinstance(item, bool)
            or not math.isfinite(item)
        ):
            return None
        vector.append(float(item))
    return vector


def _cosine_similarity(
    a: Sequence[float] | None, b: Sequence[float] | None
) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for x, y in zip(a, b):
        if (
            not isinstance(x, (int, float))
            or not isinstance(y, (int, float))
            or isinstance(x, bool)
            or isinstance(y, bool)
            or not math.isfinite(x)
            or not math.isfinite(y)
        ):
            return 0.0
        fx, fy = float(x), float(y)
        dot += fx * fy
        norm_a += fx * fx
        norm_b += fy * fy
    if norm_a <= 0.0 or norm_b <= 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (math.sqrt(norm_a) * math.sqrt(norm_b))))


def score_episode(
    *,
    episode_id: str,
    content: str,
    importance: Any,
    last_accessed_at: datetime,
    now: datetime,
    query_embedding: Sequence[float] | None = None,
    episode_embedding: Sequence[float] | None = None,
) -> ScoredEpisode | None:
    """Score an episode with 30-day half-life decay and exclude >=90-day TTL rows."""
    current = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    accessed = (
        last_accessed_at
        if last_accessed_at.tzinfo
        else last_accessed_at.replace(tzinfo=timezone.utc)
    )
    age_seconds = (current - accessed).total_seconds()
    if age_seconds >= EPISODE_TTL_DAYS * 86400:
        return None

    days = max(0.0, age_seconds / 86400.0)
    recency_term = 0.20 * (0.5 ** (days / EPISODE_HALF_LIFE_DAYS))

    if (
        isinstance(importance, (int, float))
        and not isinstance(importance, bool)
        and math.isfinite(importance)
    ):
        imp_int = max(1, min(10, int(round(float(importance)))))
    else:
        imp_int = 1

    importance_term = 0.30 * (imp_int / 10.0)
    similarity_term = 0.50 * _cosine_similarity(query_embedding, episode_embedding)
    total = recency_term + importance_term + similarity_term

    return ScoredEpisode(
        id=episode_id,
        content=content,
        importance=imp_int,
        score=total,
        recency_term=recency_term,
        importance_term=importance_term,
        similarity_term=similarity_term,
        last_accessed_at=accessed.isoformat(),
    )


class MemoryManager:
    """Stateless coordinator for JWT-scoped private memory operations."""

    def __init__(self) -> None:
        self._extractor = MemoryExtractor()

    @property
    def pending_extraction_tasks(self) -> frozenset[asyncio.Task[None]]:
        return self._extractor.pending_tasks

    def _user_client(self, auth: AuthenticatedUser) -> Client:
        return create_user_supabase_client(auth)

    def schedule_extraction(
        self,
        clone_id: str,
        session_id: str,
        user_message: str,
        assistant_response: str,
        *,
        auth: AuthenticatedUser | None = None,
        message_id: str | None = None,
        expected_user_id: str | None = None,
    ) -> asyncio.Task[None] | None:
        """Schedule non-blocking post-reply memory extraction for a verified subject."""
        subject = assert_subject_match(auth, expected_user_id)
        return self._extractor.schedule(
            auth=subject,
            clone_id=clone_id,
            session_id=session_id,
            user_message=user_message,
            assistant_response=assistant_response,
            message_id=message_id,
        )

    async def store_interaction(
        self,
        clone_id: str,
        session_id: str,
        user_message: str,
        assistant_response: str,
        *,
        auth: AuthenticatedUser | None = None,
        expected_user_id: str | None = None,
        message_id: str | None = None,
    ) -> None:
        """Schedule immediate non-blocking memory extraction without awaiting it."""
        self.schedule_extraction(
            clone_id=clone_id,
            session_id=session_id,
            user_message=user_message,
            assistant_response=assistant_response,
            auth=auth,
            expected_user_id=expected_user_id,
            message_id=message_id,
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
                .select("id, user_id, content, confidence, valid_from, valid_to")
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

        rows = [
            row
            for row in (response.data or [])
            if isinstance(row, dict)
            and row.get("user_id") in (None, subject.user_id)
            and row.get("valid_to") is None
            and isinstance(row.get("content"), str)
            and row["content"].strip()
        ]
        rows.sort(
            key=lambda r: (str(r.get("valid_from") or ""), str(r.get("id") or ""))
        )
        rows.sort(key=lambda r: str(r.get("valid_from") or ""), reverse=True)
        return rows

    async def get_scored_episodes(
        self,
        clone_id: str,
        query: str,
        *,
        auth: AuthenticatedUser | None = None,
        query_embedding: Sequence[float] | None = None,
        now: datetime | None = None,
        limit: int = EPISODE_TOP_K,
        expected_user_id: str | None = None,
    ) -> list[ScoredEpisode]:
        """Read and score caller-owned episodes within the 90-day TTL."""
        if auth is None:
            return []
        subject = assert_subject_match(auth, expected_user_id)
        current = now if now is not None else datetime.now(timezone.utc)
        cutoff_iso = (current - timedelta(days=EPISODE_TTL_DAYS)).isoformat()
        client = self._user_client(subject)
        try:
            response = (
                client.table("user_episodes")
                .select(
                    "id, user_id, content, importance, embedding, created_at, last_accessed_at"
                )
                .gt("last_accessed_at", cutoff_iso)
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

        scored: list[ScoredEpisode] = []
        for row in response.data or []:
            if not isinstance(row, dict):
                continue
            if row.get("user_id") not in (None, subject.user_id):
                continue
            content = row.get("content")
            if not isinstance(content, str) or not content.strip():
                continue
            ts = _parse_timestamp(row.get("last_accessed_at") or row.get("created_at"))
            if ts is None:
                continue
            item = score_episode(
                episode_id=str(row.get("id") or ""),
                content=content,
                importance=row.get("importance"),
                last_accessed_at=ts,
                now=current,
                query_embedding=query_embedding,
                episode_embedding=_parse_embedding(row.get("embedding")),
            )
            if item is not None:
                scored.append(item)

        scored.sort(key=lambda ep: (-ep.score, ep.id, ep.content))
        return scored[: max(0, limit)]

    async def get_episodic_context(
        self,
        clone_id: str,
        query: str,
        *,
        auth: AuthenticatedUser | None = None,
        query_embedding: Sequence[float] | None = None,
        now: datetime | None = None,
        expected_user_id: str | None = None,
    ) -> list[str]:
        """Return scored episode contents for the verified caller."""
        scored = await self.get_scored_episodes(
            clone_id,
            query,
            auth=auth,
            query_embedding=query_embedding,
            now=now,
            expected_user_id=expected_user_id,
        )
        return [ep.content for ep in scored]

    async def get_relationship_state(
        self,
        *,
        auth: AuthenticatedUser | None,
        expected_user_id: str | None = None,
    ) -> dict[str, Any]:
        """Return a fresh copy of the caller's relationship JSONB state."""
        subject = assert_subject_match(auth, expected_user_id)
        client = self._user_client(subject)
        try:
            response = (
                client.table("user_relationship_state")
                .select("user_id, state")
                .execute()
            )
        except Exception as exc:
            logger.warning(
                "relationship_state_read_failed",
                user_id=subject.user_id,
                error_type=type(exc).__name__,
            )
            return {}

        for row in response.data or []:
            if not isinstance(row, dict):
                continue
            if row.get("user_id") not in (None, subject.user_id):
                continue
            state = row.get("state")
            if isinstance(state, dict):
                return copy.deepcopy(state)
        return {}

    async def load_private_context(
        self,
        clone_id: str,
        query: str,
        *,
        auth: AuthenticatedUser | None,
        query_embedding: Sequence[float] | None = None,
        now: datetime | None = None,
        expected_user_id: str | None = None,
    ) -> PrivateMemoryContext:
        """Assemble request-local active facts, decayed episodes and relationship state."""
        if auth is None:
            return PrivateMemoryContext()
        subject = assert_subject_match(auth, expected_user_id)
        raw_facts = await self.get_active_memories(
            auth=subject, expected_user_id=expected_user_id
        )
        facts = tuple(
            ActiveFact(
                id=str(row.get("id") or ""),
                content=str(row["content"]),
                confidence=float(row.get("confidence", 1.0))
                if not isinstance(row.get("confidence", 1.0), bool)
                else 1.0,
                valid_from=str(row["valid_from"])
                if row.get("valid_from") is not None
                else None,
            )
            for row in raw_facts
        )
        episodes = tuple(
            await self.get_scored_episodes(
                clone_id,
                query,
                auth=subject,
                query_embedding=query_embedding,
                now=now,
                expected_user_id=expected_user_id,
            )
        )
        relationship = await self.get_relationship_state(
            auth=subject, expected_user_id=expected_user_id
        )
        return PrivateMemoryContext(
            facts=facts, episodes=episodes, relationship_state=relationship
        )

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

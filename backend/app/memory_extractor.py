"""Immediate post-reply non-blocking memory extraction with retries and DLQ."""

from __future__ import annotations

import asyncio
import json
import uuid
from collections import OrderedDict
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

import structlog
from pydantic import BaseModel, ConfigDict, Field

from app.auth import AuthenticatedUser, assert_subject_match, create_user_supabase_client
from app.embedder import embed_texts
from app.llm_client import generate
from app.prompt_builder import PromptResult

logger = structlog.get_logger(__name__)

EXTRACTION_BACKOFF_DELAYS: tuple[float, ...] = (1.0, 2.0, 4.0)
REFLECTION_IMPORTANCE_THRESHOLD = 7
REFLECTION_SUM_THRESHOLD = 15
MAX_DEDUP_KEYS = 2048

EXTRACTION_SYSTEM_PROMPT = (
    "Extract durable user memory updates from one completed conversation turn. "
    "Return ONLY valid JSON matching: "
    '{"operations":[{"op":"ADD|UPDATE|INVALIDATE|NOOP","content":null,"target_id":null,"confidence":1.0}],'
    '"episode":{"content":"...","importance":5},"relationship_updates":{}}. '
    "Only reference target_id values present in the supplied active facts."
)


class MemoryOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["ADD", "UPDATE", "INVALIDATE", "NOOP"]
    content: str | None = Field(default=None, max_length=1000)
    target_id: str | None = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)


class EpisodeExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=1000)
    importance: int = Field(ge=1, le=10)


class ExtractionPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    operations: list[MemoryOperation] = Field(default_factory=list)
    episode: EpisodeExtraction | None = None
    relationship_updates: dict[str, Any] | None = None


def _canonical_uuid(value: str | None) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        return str(UUID(value.strip()))
    except ValueError:
        return None


def parse_extraction_plan(raw_text: str) -> ExtractionPlan:
    """Strip optional markdown code fences and strictly validate extraction JSON."""
    text = raw_text.strip()
    if text.startswith("```"):
        lines = [line for line in text.splitlines() if not line.strip().startswith("```")]
        text = "\n".join(lines).strip()
    return ExtractionPlan.model_validate_json(text)


async def _embed_document_text(text: str, clone_id: str) -> str:
    embeddings: list[list[float]] = []
    async for batch, _ in embed_texts(
        [text], clone_id=clone_id, task_type="RETRIEVAL_DOCUMENT"
    ):
        embeddings.extend(batch)
    if not embeddings:
        raise RuntimeError("No embeddings returned for extracted memory.")
    return json.dumps(embeddings[0], separators=(",", ":"))


def _build_extraction_prompt(
    active_facts: Sequence[dict[str, Any]],
    user_message: str,
    assistant_response: str,
) -> PromptResult:
    facts_payload = [
        {"id": str(row.get("id")), "content": str(row.get("content", ""))}
        for row in active_facts
        if row.get("id") and row.get("content")
    ]
    user_prompt = json.dumps(
        {
            "active_facts": facts_payload,
            "user_message": user_message,
            "assistant_response": assistant_response,
        },
        ensure_ascii=False,
    )
    return PromptResult(
        system_prompt=EXTRACTION_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        total_tokens=0,
        context_chunks_used=0,
    )


class MemoryExtractor:
    """Schedules non-blocking post-reply extraction tasks retained until completion."""

    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()
        self._dedup: OrderedDict[tuple[str, str], str] = OrderedDict()

    @property
    def pending_tasks(self) -> frozenset[asyncio.Task[None]]:
        return frozenset(self._tasks)

    def schedule(
        self,
        *,
        auth: AuthenticatedUser | None,
        clone_id: str,
        session_id: str,
        user_message: str,
        assistant_response: str,
        message_id: str | None = None,
        backoff_delays: Sequence[float] = EXTRACTION_BACKOFF_DELAYS,
        sleep_fn: Callable[[float], Awaitable[Any]] = asyncio.sleep,
        clock: Callable[[], datetime] | None = None,
    ) -> asyncio.Task[None] | None:
        """Schedule one deduplicated background extraction without awaiting it."""
        subject = assert_subject_match(auth)
        msg_uuid = _canonical_uuid(message_id) or str(uuid.uuid4())
        key = (subject.user_id, msg_uuid)
        if key in self._dedup:
            return None

        while len(self._dedup) >= MAX_DEDUP_KEYS:
            self._dedup.popitem(last=False)
        self._dedup[key] = "pending"

        now_fn = clock or (lambda: datetime.now(timezone.utc))
        task = asyncio.create_task(
            self._run_with_retries(
                subject=subject,
                clone_id=clone_id,
                session_id=session_id,
                message_id=msg_uuid,
                user_message=user_message,
                assistant_response=assistant_response,
                backoff_delays=tuple(backoff_delays),
                sleep_fn=sleep_fn,
                clock=now_fn,
            )
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _run_with_retries(
        self,
        *,
        subject: AuthenticatedUser,
        clone_id: str,
        session_id: str,
        message_id: str,
        user_message: str,
        assistant_response: str,
        backoff_delays: tuple[float, ...],
        sleep_fn: Callable[[float], Awaitable[Any]],
        clock: Callable[[], datetime],
    ) -> None:
        key = (subject.user_id, message_id)
        max_attempts = len(backoff_delays) + 1
        last_error = "unknown"

        for attempt in range(1, max_attempts + 1):
            try:
                await self._extract_once(
                    subject=subject,
                    clone_id=clone_id,
                    session_id=session_id,
                    message_id=message_id,
                    user_message=user_message,
                    assistant_response=assistant_response,
                    clock=clock,
                )
                self._dedup[key] = "done"
                return
            except asyncio.CancelledError:
                self._dedup.pop(key, None)
                raise
            except Exception as exc:
                last_error = f"{type(exc).__name__}: {str(exc)[:200]}"
                logger.warning(
                    "memory_extraction_retry",
                    attempt=attempt,
                    max_attempts=max_attempts,
                    error_type=type(exc).__name__,
                )
                if attempt <= len(backoff_delays):
                    await sleep_fn(backoff_delays[attempt - 1])

        self._write_dlq(
            subject=subject,
            clone_id=clone_id,
            message_id=message_id,
            last_error=last_error,
            attempts=max_attempts,
            clock=clock,
        )
        self._dedup[key] = "done"

    async def _extract_once(
        self,
        *,
        subject: AuthenticatedUser,
        clone_id: str,
        session_id: str,
        message_id: str,
        user_message: str,
        assistant_response: str,
        clock: Callable[[], datetime],
    ) -> None:
        client = create_user_supabase_client(subject)
        now = clock()
        now_iso = now.isoformat()

        active_resp = (
            client.table("user_memories")
            .select("id, user_id, content, valid_to")
            .is_("valid_to", "null")
            .execute()
        )
        active_rows = [
            row
            for row in (active_resp.data or [])
            if isinstance(row, dict)
            and row.get("user_id") in (None, subject.user_id)
            and row.get("valid_to") is None
        ]
        owned_active_ids = {
            cid for row in active_rows if (cid := _canonical_uuid(row.get("id"))) is not None
        }

        prompt = _build_extraction_prompt(active_rows, user_message, assistant_response)
        llm_resp = await generate(
            prompt, clone_id=clone_id, session_id=session_id
        )
        plan = parse_extraction_plan(llm_resp.text)

        for op in plan.operations:
            if op.op == "NOOP":
                continue
            if op.op == "INVALIDATE":
                target = _canonical_uuid(op.target_id)
                if target is None or target not in owned_active_ids:
                    continue
                (
                    client.table("user_memories")
                    .update({"valid_to": now_iso})
                    .eq("id", target)
                    .eq("user_id", subject.user_id)
                    .is_("valid_to", "null")
                    .execute()
                )
                owned_active_ids.discard(target)
                continue
            if op.op == "UPDATE":
                target = _canonical_uuid(op.target_id)
                if (
                    target is None
                    or target not in owned_active_ids
                    or not op.content
                    or not op.content.strip()
                ):
                    continue
                (
                    client.table("user_memories")
                    .update({"valid_to": now_iso})
                    .eq("id", target)
                    .eq("user_id", subject.user_id)
                    .is_("valid_to", "null")
                    .execute()
                )
                owned_active_ids.discard(target)
                vec = await _embed_document_text(op.content.strip(), clone_id)
                client.table("user_memories").insert(
                    {
                        "user_id": subject.user_id,
                        "content": op.content.strip(),
                        "confidence": op.confidence,
                        "valid_from": now_iso,
                        "embedding": vec,
                    }
                ).execute()
                continue
            if op.op == "ADD" and op.content and op.content.strip():
                vec = await _embed_document_text(op.content.strip(), clone_id)
                client.table("user_memories").insert(
                    {
                        "user_id": subject.user_id,
                        "content": op.content.strip(),
                        "confidence": op.confidence,
                        "valid_from": now_iso,
                        "embedding": vec,
                    }
                ).execute()

        recent_sum = 0
        if plan.episode is not None:
            ep_vec = await _embed_document_text(plan.episode.content.strip(), clone_id)
            client.table("user_episodes").insert(
                {
                    "user_id": subject.user_id,
                    "content": plan.episode.content.strip(),
                    "importance": plan.episode.importance,
                    "embedding": ep_vec,
                    "last_accessed_at": now_iso,
                }
            ).execute()
            recent_sum = plan.episode.importance

        should_reflect = bool(plan.relationship_updates) or (
            plan.episode is not None
            and plan.episode.importance >= REFLECTION_IMPORTANCE_THRESHOLD
        )
        if not should_reflect and plan.episode is not None:
            try:
                ep_resp = (
                    client.table("user_episodes")
                    .select("importance")
                    .execute()
                )
                recent_sum = sum(
                    int(r["importance"])
                    for r in (ep_resp.data or [])
                    if isinstance(r, dict)
                    and isinstance(r.get("importance"), int)
                    and not isinstance(r.get("importance"), bool)
                )
                should_reflect = recent_sum >= REFLECTION_SUM_THRESHOLD
            except Exception:
                should_reflect = False

        if should_reflect:
            existing_state: dict[str, Any] = {}
            rel_resp = (
                client.table("user_relationship_state")
                .select("user_id, state")
                .execute()
            )
            for row in rel_resp.data or []:
                if (
                    isinstance(row, dict)
                    and row.get("user_id") in (None, subject.user_id)
                    and isinstance(row.get("state"), dict)
                ):
                    existing_state = dict(row["state"])
                    break
            merged = {
                **existing_state,
                **(plan.relationship_updates or {}),
                "last_reflection_at": now_iso,
                "last_reflection_message_id": message_id,
                "recent_importance_sum": recent_sum,
            }
            if plan.episode is not None:
                merged["last_reflection_note"] = plan.episode.content.strip()[:200]
            client.table("user_relationship_state").upsert(
                {"user_id": subject.user_id, "state": merged},
                on_conflict="user_id",
            ).execute()

    def _write_dlq(
        self,
        *,
        subject: AuthenticatedUser,
        clone_id: str,
        message_id: str,
        last_error: str,
        attempts: int,
        clock: Callable[[], datetime],
    ) -> None:
        try:
            client = create_user_supabase_client(subject)
            next_retry = (clock() + timedelta(minutes=15)).isoformat()
            client.table("memory_extraction_dlq").insert(
                {
                    "user_id": subject.user_id,
                    "message_id": message_id,
                    "payload": {"clone_id": clone_id, "message_id": message_id},
                    "last_error": last_error,
                    "attempts": attempts,
                    "next_retry_at": next_retry,
                }
            ).execute()
        except Exception as exc:
            logger.error(
                "memory_extraction_dlq_write_failed",
                error_type=type(exc).__name__,
            )

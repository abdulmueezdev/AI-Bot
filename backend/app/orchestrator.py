"""Orchestrator — the full RAG pipeline from query to response.

Pipeline: validate_clone → check_session_timeout → sanitize → embed_query
         → vector_search → check_similarity → fetch_memory → fetch_calendar
         → build_prompt → call_llm → store_interaction → return_response
"""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncGenerator
from contextlib import aclosing
from dataclasses import dataclass

import structlog
from fastapi import HTTPException

from app.auth import AuthenticatedUser
from app.calendar_sync import get_calendar_sync
from app.config import get_settings
from app.embedder import embed_query
from app.llm_client import LLMResponse, generate, generate_stream
from app.memory_manager import MemoryManager, get_memory_manager
from app.owner_service import record_completed_message
from app.prompt_builder import PromptResult, build_prompt, detect_calendar_query
from app.reranker import rerank_passages
from app.safety import sanitize_input, validate_clone_id
from app.vector_store import query as vector_query

logger = structlog.get_logger(__name__)


class ChatResult:
    """Result of a chat interaction."""

    def __init__(
        self,
        *,
        response: str,
        clone_id: str,
        session_id: str,
        model_used: str,
        provider: str,
        context_chunks_used: int,
        latency_ms: float,
        used_fallback_context: bool,
        message_id: str = "",
    ) -> None:
        self.response = response
        self.clone_id = clone_id
        self.session_id = session_id
        self.model_used = model_used
        self.provider = provider
        self.context_chunks_used = context_chunks_used
        self.latency_ms = latency_ms
        self.used_fallback_context = used_fallback_context
        self.message_id = message_id


@dataclass
class _Chat:
    clone_id: str
    session_id: str
    message: str
    prompt: PromptResult
    memory: MemoryManager | None
    auth: AuthenticatedUser | None
    memory_hits_count: int

    async def store(self, text: str, *, message_id: str) -> None:
        """Save only a completed authenticated turn."""
        if self.auth is None or self.memory is None:
            return
        record_completed_message(
            auth=self.auth,
            message_id=message_id,
            clone_id=self.clone_id,
            prompt_snapshot=self.message,
            response_snapshot=text,
        )
        await self.memory.store_interaction(
            clone_id=self.clone_id,
            session_id=self.session_id,
            user_message=self.message,
            assistant_response=text,
            auth=self.auth,
            message_id=message_id,
        )


async def _prepare(
    clone_id: str,
    message: str,
    session_id: str | None,
    *,
    auth: AuthenticatedUser | None = None,
) -> _Chat:
    """Validate the request and assemble context for either transport."""
    settings = get_settings()

    if not session_id:
        session_id = uuid.uuid4().hex[:12]

    log = logger.bind(clone_id=clone_id, session_id=session_id)

    validate_clone_id(clone_id)

    cleaned_message = sanitize_input(message)
    if not cleaned_message.strip():
        raise HTTPException(status_code=422, detail="Message is empty after sanitization")

    log.info("chat_pipeline_start", message_length=len(cleaned_message))

    query_embedding = await embed_query(cleaned_message, clone_id=clone_id)

    retrieval_results = await vector_query(
        clone_id, query_embedding, query_text=cleaned_message
    )
    if clone_id == "alucard" and retrieval_results:
        retrieval_results = await rerank_passages(cleaned_message, retrieval_results)

    # RRF and reranker scores are rank-based, not cosine similarities.
    below_threshold = True
    if retrieval_results:
        is_ranked = all(
            r.metadata.get("retrieval_mode") in ("hybrid_rrf", "reranked")
            for r in retrieval_results
        )
        if is_ranked:
            below_threshold = False
        else:
            max_similarity = max(r.similarity for r in retrieval_results)
            below_threshold = max_similarity < settings.similarity_threshold
            if below_threshold:
                log.warning(
                    "similarity_below_threshold",
                    max_similarity=max_similarity,
                    threshold=settings.similarity_threshold,
                )

    mm: MemoryManager | None = None
    history: list[dict[str, str]] = []
    episodic_summaries: list[str] = []
    active_memories: list[dict[str, object]] = []
    entity_context: list[dict[str, str]] = []
    dialectic_context: list[str] = []
    if auth is not None:
        mm = get_memory_manager()
        episodic_summaries = await mm.get_episodic_context(
            clone_id, cleaned_message, auth=auth
        )
        active_memories = await mm.get_active_memories(auth=auth)

    prompt_memories = [
        *[
            str(row["content"])
            for row in active_memories
            if isinstance(row.get("content"), str)
        ],
        *episodic_summaries,
    ]
    memory_hits_count = len(episodic_summaries) + len(active_memories)

    calendar_context: str | None = None
    inject_calendar = detect_calendar_query(cleaned_message)
    if inject_calendar:
        cs = get_calendar_sync()
        calendar_context = await cs.get_schedule_context(clone_id)

    prompt = build_prompt(
        clone_id,
        cleaned_message,
        retrieval_results,
        below_threshold=below_threshold,
        history=history,
        calendar_context=calendar_context,
        episodic_summaries=prompt_memories,
        entity_context=entity_context,
        dialectic_context=dialectic_context,
        inject_calendar=inject_calendar,
    )

    return _Chat(
        clone_id,
        session_id,
        cleaned_message,
        prompt,
        mm,
        auth,
        memory_hits_count,
    )


@dataclass(frozen=True)
class ChatDelta:
    token: str
    citations: tuple[str, ...]
    memory_hits_count: int
    message_id: str


async def stream_chat(
    clone_id: str,
    message: str,
    session_id: str | None = None,
    *,
    auth: AuthenticatedUser | None = None,
) -> AsyncGenerator[ChatDelta, None]:
    """Stream one turn and commit memory only after upstream completion."""
    chat = await _prepare(clone_id, message, session_id, auth=auth)
    message_id = uuid.uuid4().hex
    parts: list[str] = []
    stream = generate_stream(chat.prompt, clone_id=clone_id, session_id=chat.session_id)
    async with aclosing(stream):
        async for delta in stream:
            parts.append(delta.text)
            yield ChatDelta(delta.text, chat.prompt.citations, chat.memory_hits_count, message_id)
    await chat.store("".join(parts), message_id=message_id)


async def handle_chat(
    clone_id: str,
    message: str,
    session_id: str | None = None,
    *,
    auth: AuthenticatedUser | None = None,
) -> ChatResult:
    """Generate one JSON reply and record the completed turn."""
    start_time = time.monotonic()
    chat = await _prepare(clone_id, message, session_id, auth=auth)
    session_id = chat.session_id
    prompt = chat.prompt
    message_id = uuid.uuid4().hex
    log = logger.bind(clone_id=clone_id, session_id=session_id)
    llm_response: LLMResponse = await generate(
        prompt, clone_id=clone_id, session_id=session_id
    )
    await chat.store(llm_response.text, message_id=message_id)

    # Step 12: Assemble result
    total_latency = (time.monotonic() - start_time) * 1000

    log.info(
        "chat_pipeline_complete",
        total_latency_ms=round(total_latency, 1),
        model_used=llm_response.model_used,
        provider=llm_response.provider,
        context_chunks=prompt.context_chunks_used,
        used_fallback=prompt.used_fallback,
        response_length=len(llm_response.text),
        tokens_used=llm_response.tokens_used,
    )

    return ChatResult(
        response=llm_response.text,
        clone_id=clone_id,
        session_id=session_id,
        model_used=llm_response.model_used,
        provider=llm_response.provider,
        context_chunks_used=prompt.context_chunks_used,
        latency_ms=round(total_latency, 1),
        used_fallback_context=prompt.used_fallback,
        message_id=message_id,
    )

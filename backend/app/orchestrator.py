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

from app.config import get_settings
from app.embedder import embed_query
from app.llm_client import LLMResponse, generate, generate_stream
from app.memory_manager import MemoryManager, get_memory_manager
from app.calendar_sync import get_calendar_sync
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
    ) -> None:
        self.response = response
        self.clone_id = clone_id
        self.session_id = session_id
        self.model_used = model_used
        self.provider = provider
        self.context_chunks_used = context_chunks_used
        self.latency_ms = latency_ms
        self.used_fallback_context = used_fallback_context


@dataclass
class _Chat:
    clone_id: str
    session_id: str
    message: str
    prompt: PromptResult
    memory: MemoryManager
    memory_hits_count: int

    async def store(self, text: str) -> None:
        """Save only a completed turn."""
        await self.memory.store_interaction(
            clone_id=self.clone_id,
            session_id=self.session_id,
            user_message=self.message,
            assistant_response=text,
        )


async def _prepare(clone_id: str, message: str, session_id: str | None) -> _Chat:
    """Validate the request and assemble context for either transport."""
    settings = get_settings()

    # Generate session ID if not provided
    if not session_id:
        session_id = uuid.uuid4().hex[:12]

    log = logger.bind(clone_id=clone_id, session_id=session_id)

    # Step 1: Validate clone ID
    validate_clone_id(clone_id)

    # Step 2: Sanitize input
    cleaned_message = sanitize_input(message)
    if not cleaned_message.strip():
        raise HTTPException(status_code=422, detail="Message is empty after sanitization")

    log.info("chat_pipeline_start", message_length=len(cleaned_message))

    # Step 3: Check for session timeout (flush old session if needed)
    mm = get_memory_manager()
    if mm._check_session_timeout(clone_id, session_id):
        log.info("session_timeout_detected", session_id=session_id)
        await mm.flush_session(clone_id, session_id)

    # Step 4: Embed the query
    query_embedding = await embed_query(cleaned_message, clone_id=clone_id)

    # Step 5: Vector search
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

    # Step 7: Fetch memory context
    history = await mm.get_session_context(clone_id, session_id)
    episodic_summaries = await mm.get_episodic_context(clone_id, cleaned_message)
    entity_context = await mm.get_entity_context(clone_id, cleaned_message)
    dialectic_context = await mm.get_dialectic_context(clone_id, cleaned_message)

    # Step 8: Fetch calendar context (only if query seems calendar-related)
    calendar_context: str | None = None
    inject_calendar = detect_calendar_query(cleaned_message)
    if inject_calendar:
        cs = get_calendar_sync()
        calendar_context = await cs.get_schedule_context(clone_id)

    # Step 9: Build prompt with all context blocks
    prompt = build_prompt(
        clone_id,
        cleaned_message,
        retrieval_results,
        below_threshold=below_threshold,
        history=history,
        calendar_context=calendar_context,
        episodic_summaries=episodic_summaries,
        entity_context=entity_context,
        dialectic_context=dialectic_context,
        inject_calendar=inject_calendar,
    )

    return _Chat(
        clone_id, session_id, cleaned_message, prompt, mm,
        len(episodic_summaries or []) + len(entity_context or []),
    )


@dataclass(frozen=True)
class ChatDelta:
    token: str
    citations: tuple[str, ...]
    memory_hits_count: int
    message_id: str


async def stream_chat(
    clone_id: str, message: str, session_id: str | None = None
) -> AsyncGenerator[ChatDelta, None]:
    """Stream one turn and commit memory only after upstream completion."""
    chat = await _prepare(clone_id, message, session_id)
    message_id = uuid.uuid4().hex
    parts: list[str] = []
    stream = generate_stream(chat.prompt, clone_id=clone_id, session_id=chat.session_id)
    async with aclosing(stream):
        async for delta in stream:
            parts.append(delta.text)
            yield ChatDelta(delta.text, chat.prompt.citations, chat.memory_hits_count, message_id)
    await chat.store("".join(parts))


async def handle_chat(
    clone_id: str, message: str, session_id: str | None = None
) -> ChatResult:
    """Generate one JSON reply and record the completed turn."""
    start_time = time.monotonic()
    chat = await _prepare(clone_id, message, session_id)
    session_id = chat.session_id
    prompt = chat.prompt
    log = logger.bind(clone_id=clone_id, session_id=session_id)
    llm_response: LLMResponse = await generate(
        prompt, clone_id=clone_id, session_id=session_id
    )
    await chat.store(llm_response.text)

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
    )

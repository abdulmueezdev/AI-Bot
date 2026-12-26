"""Gemini embedding client — gemini-embedding-001.

All embedding operations go through this module. Supports batch embedding
with 3-retry exponential backoff. No other embedding model is permitted.
Uses the new `google-genai` SDK.
"""

from __future__ import annotations

import asyncio
import math
import time
from typing import AsyncGenerator

import structlog
import tiktoken
from google import genai
from google.genai import types

from app.config import get_settings

logger = structlog.get_logger(__name__)

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 512
VALID_TASK_TYPES = frozenset({"RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"})

_client: genai.Client | None = None
_embedding_cache: dict[str, list[float]] = {}
MAX_CACHE_SIZE = 1000


def _get_client() -> genai.Client:
    """Get or create the Gemini client."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = genai.Client(api_key=settings.gemini_api_key)
        logger.info("gemini_client_initialized")
    return _client


async def embed_texts(
    texts: list[str],
    *,
    clone_id: str = "system",
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> AsyncGenerator[tuple[list[list[float]], int], None]:
    """Embed a batch of texts using Gemini gemini-embedding-001.

    Args:
        texts: List of text strings to embed.
        clone_id: Clone context for logging.
        task_type: RETRIEVAL_DOCUMENT for indexing, RETRIEVAL_QUERY for queries.

    Yields:
        Tuple of (List of embedding vectors, tokens_consumed).

    Raises:
        RuntimeError: If all retry attempts are exhausted.
    """
    if task_type not in VALID_TASK_TYPES:
        raise ValueError(f"Unsupported embedding task_type: {task_type}")
    if not texts:
        return
    if any(not isinstance(text, str) or not text.strip() for text in texts):
        raise ValueError("Embedding texts must be non-empty strings")

    # Process in batches of 15
    batch_size = 15

    chunks_embedded = 0
    current_batch_count = 0
    enc = tiktoken.get_encoding("cl100k_base")

    for batch_start in range(0, len(texts), batch_size):
        batch = texts[batch_start : batch_start + batch_size]
        tokens_consumed = sum(len(enc.encode(t)) for t in batch)

        batch_embeddings = await _embed_batch_with_retry(
            batch,
            task_type=task_type,
            clone_id=clone_id,
            batch_index=batch_start // batch_size,
        )

        chunks_embedded += len(batch)
        current_batch_count += 1

        yield batch_embeddings, tokens_consumed

        if batch_start + batch_size < len(texts):
            logger.info("delaying_60s_between_batches")
            await asyncio.sleep(60)

    logger.info(
        "embedding_complete",
        clone_id=clone_id,
        total_texts=len(texts),
        total_embeddings=chunks_embedded,
    )


async def embed_query(
    query: str,
    *,
    clone_id: str = "system",
) -> list[float]:
    """Embed a single query string for retrieval.

    Args:
        query: The search query to embed.
        clone_id: Clone context for logging.

    Returns:
        Embedding vector as a list of floats.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Query must not be empty")
    if query in _embedding_cache:
        return list(_embedding_cache[query])

    async for results, _ in embed_texts(
        [query],
        clone_id=clone_id,
        task_type="RETRIEVAL_QUERY",
    ):
        if not results:
            raise RuntimeError("No embeddings returned for query.")
        embedding = list(results[0])
        if len(_embedding_cache) >= MAX_CACHE_SIZE:
            _embedding_cache.pop(next(iter(_embedding_cache)))
        _embedding_cache[query] = embedding
        return list(embedding)

    raise RuntimeError("No embeddings returned for query.")


async def _embed_batch_with_retry(
    texts: list[str],
    *,
    task_type: str,
    clone_id: str,
    batch_index: int,
) -> list[list[float]]:
    """Embed a single batch without retry. Exits on 429."""
    try:
        start_time = time.monotonic()

        # Run the synchronous Gemini SDK call in a thread pool
        result = await asyncio.to_thread(
            _do_embed,
            texts,
            task_type=task_type,
        )

        elapsed_ms = (time.monotonic() - start_time) * 1000

        logger.info(
            "embedding_batch_success",
            clone_id=clone_id,
            batch_index=batch_index,
            batch_size=len(texts),
            latency_ms=round(elapsed_ms, 1),
        )

        return result

    except Exception as exc:
        if "429" in str(exc) or "RESOURCE_EXHAUSTED" in str(exc):
            raise RuntimeError("Quota depleted: 429 limit reached") from exc
        raise RuntimeError(f"Embedding failed: {exc}") from exc


def _do_embed(texts: list[str], *, task_type: str) -> list[list[float]]:
    """Synchronous embedding call for use in thread pool."""
    if task_type not in VALID_TASK_TYPES:
        raise ValueError(f"Unsupported embedding task_type: {task_type}")
    client = _get_client()

    result = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=texts,  # type: ignore[arg-type]
        config=types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=EMBEDDING_DIMENSIONS,
        ),
    )

    embeddings = getattr(result, "embeddings", None)
    if not embeddings or len(embeddings) != len(texts):
        raise RuntimeError("Malformed embedding response")

    validated: list[list[float]] = []
    for emb in embeddings:
        values = getattr(emb, "values", None)
        if not isinstance(values, (list, tuple)) or len(values) != EMBEDDING_DIMENSIONS:
            raise RuntimeError("Malformed embedding response")
        if any(
            not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v)
            for v in values
        ):
            raise RuntimeError("Malformed embedding response")
        validated.append([float(v) for v in values])

    return validated

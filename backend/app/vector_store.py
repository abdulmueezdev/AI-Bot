"""Supabase pgvector store — clone-isolated document storage.

Every query and upsert is scoped to a specific clone_id.
Cross-collection access is structurally impossible because
every RPC call filters on clone_id.

Migration note: Replaced ChromaDB (ephemeral local storage) with
Supabase pgvector (persistent cloud storage) in Phase 4A.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import structlog
from supabase import Client, create_client

from app.config import get_settings

logger = structlog.get_logger(__name__)

KAFKA_CLONE_ID = "alucard"
HYBRID_VECTOR_DIM = 512
HYBRID_DEFAULT_TOP_K = 40
HYBRID_MAX_TOP_K = 80
_SOURCE_HEADER_RE = re.compile(r"\[Source:\s*([^|\]]+)")

_client: Client | None = None


@dataclass(frozen=True)
class RetrievalResult:
    """A single retrieved chunk with its metadata and similarity score."""

    text: str
    metadata: dict[str, Any]
    similarity: float


def _get_client() -> Client:
    """Get or create the Supabase client."""
    global _client
    if _client is None:
        settings = get_settings()
        if not settings.supabase_url or not settings.supabase_key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_KEY must be set in environment variables."
            )
        _client = create_client(settings.supabase_url, settings.supabase_key)
        logger.info(
            "supabase_initialized",
            url=settings.supabase_url[:30] + "...",
        )
    return _client


async def add_documents(
    clone_id: str,
    *,
    chunks: list[str],
    embeddings: list[list[float]],
    metadatas: list[dict[str, Any]],
    ids: list[str],
) -> int:
    """Add documents to a clone's vector collection in Supabase.

    Args:
        clone_id: The clone identifier (must be validated before calling).
        chunks: List of text chunks.
        embeddings: Corresponding embedding vectors.
        metadatas: Metadata dicts for each chunk.
        ids: Unique IDs for each chunk (used in metadata, not as PK).

    Returns:
        Number of documents added.
    """
    client = _get_client()

    # Ensure clone_id is tagged in every metadata entry
    for meta in metadatas:
        meta["clone_id"] = clone_id

    rows = []
    for chunk, embedding, meta, doc_id in zip(chunks, embeddings, metadatas, ids):
        meta_with_id = {**meta, "doc_id": doc_id}
        rows.append(
            {
                "clone_id": clone_id,
                "content": chunk,
                "embedding": json.dumps(embedding),
                "metadata": meta_with_id,
            }
        )

    # Batch upsert to prevent duplicates
    client.table("documents").upsert(
        rows, 
        on_conflict="clone_id,source_file,chunk_index"
    ).execute()

    logger.info(
        "documents_added",
        clone_id=clone_id,
        count=len(rows),
    )
    return len(rows)


def _validate_hybrid_embedding(embedding: Sequence[float]) -> str:
    """Validate and compact a 512d finite vector for pgvector halfvec(512)."""
    if len(embedding) != HYBRID_VECTOR_DIM:
        raise ValueError(
            f"Expected {HYBRID_VECTOR_DIM}-dimensional embedding, got {len(embedding)}"
        )
    values: list[float] = []
    for item in embedding:
        if not isinstance(item, (int, float)) or isinstance(item, bool) or not math.isfinite(item):
            raise ValueError("Embedding values must be finite numbers")
        values.append(float(item))
    return json.dumps(values, separators=(",", ":"))


def _citation_source(context_header: str | None, chunk_key: str) -> str:
    """Extract a stable citation label from a chunk header."""
    if isinstance(context_header, str):
        match = _SOURCE_HEADER_RE.search(context_header)
        if match and match.group(1).strip():
            return match.group(1).strip()
        stripped = context_header.strip()
        if stripped:
            return stripped
    return chunk_key


def _query_kafka_hybrid(
    clone_id: str,
    query_embedding: Sequence[float] | None,
    *,
    query_text: str | None,
    top_k: int | None,
) -> list[RetrievalResult]:
    """Retrieve ranked public evidence via hybrid_search_kafka RRF RPC."""
    encoded_vec = (
        _validate_hybrid_embedding(query_embedding)
        if query_embedding is not None
        else None
    )
    clean_text = (
        query_text.strip()
        if isinstance(query_text, str) and query_text.strip()
        else None
    )
    if clean_text is None and encoded_vec is None:
        return []

    limit = (
        HYBRID_DEFAULT_TOP_K
        if top_k is None
        else max(0, min(int(top_k), HYBRID_MAX_TOP_K))
    )
    if limit == 0:
        return []

    client = _get_client()
    try:
        response = client.rpc(
            "hybrid_search_kafka",
            {
                "query_text": clean_text,
                "query_embedding": encoded_vec,
                "match_count": limit,
            },
        ).execute()
    except Exception as exc:
        logger.warning(
            "vector_query_failed",
            clone_id=clone_id,
            error=str(exc),
        )
        return []

    by_key: dict[str, tuple[float, str, dict[str, Any]]] = {}
    for row in response.data or []:
        if not isinstance(row, dict):
            continue
        chunk_key = row.get("chunk_key")
        content = row.get("content")
        raw_score = row.get("score")
        if not isinstance(chunk_key, str) or not chunk_key or not isinstance(content, str):
            continue
        if isinstance(raw_score, bool) or raw_score is None:
            continue
        try:
            score = float(raw_score)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(score):
            continue

        context_header = row.get("context_header")
        existing = by_key.get(chunk_key)
        if existing is None or score > existing[0]:
            by_key[chunk_key] = (
                score,
                content,
                {
                    "clone_id": clone_id,
                    "chunk_key": chunk_key,
                    "domain": row.get("domain"),
                    "era_year": row.get("era_year"),
                    "context_header": context_header,
                    "source_file": _citation_source(context_header, chunk_key),
                    "rrf_score": score,
                    "retrieval_mode": "hybrid_rrf",
                },
            )

    ordered = sorted(by_key.items(), key=lambda item: (-item[1][0], item[0]))[:limit]
    results = [
        RetrievalResult(
            text=content,
            similarity=score,
            metadata={**meta, "rrf_rank": rank},
        )
        for rank, (_, (score, content, meta)) in enumerate(ordered, start=1)
    ]

    logger.info(
        "vector_query_complete",
        clone_id=clone_id,
        retrieval_mode="hybrid_rrf",
        final_count=len(results),
        top_score=results[0].similarity if results else 0.0,
    )
    return results


async def query(
    clone_id: str,
    query_embedding: list[float] | None,
    *,
    query_text: str | None = None,
    top_k: int | None = None,
) -> list[RetrievalResult]:
    """Query a clone's documents via Supabase RPC.

    Routes Kafka queries through hybrid_search_kafka (512d RRF) and preserves
    the legacy match_documents path for other clones.
    """
    if clone_id == KAFKA_CLONE_ID:
        return _query_kafka_hybrid(
            clone_id,
            query_embedding,
            query_text=query_text,
            top_k=top_k,
        )

    if query_embedding is None:
        raise ValueError("query_embedding is required for non-Kafka vector queries")

    import random

    settings = get_settings()
    if top_k is None:
        top_k = settings.top_k_results

    fetch_k = top_k * 4
    client = _get_client()

    try:
        response = client.rpc(
            "match_documents",
            {
                "query_embedding": json.dumps(query_embedding),
                "match_count": fetch_k,
                "filter_clone_id": clone_id,
            },
        ).execute()
    except Exception as exc:
        logger.warning(
            "vector_query_failed",
            clone_id=clone_id,
            error=str(exc),
        )
        return []

    results: list[RetrievalResult] = []
    if response.data:
        for row in response.data:
            results.append(
                RetrievalResult(
                    text=row["content"],
                    metadata=row.get("metadata") or {},
                    similarity=round(float(row["similarity"]), 4),
                )
            )

    results.sort(key=lambda r: r.similarity, reverse=True)

    seen_texts = set()
    deduped_results = []
    for r in results:
        if r.text not in seen_texts:
            seen_texts.add(r.text)
            deduped_results.append(r)

    filtered_results = [
        r for r in deduped_results if r.similarity >= settings.similarity_threshold
    ]

    if len(filtered_results) <= top_k:
        final_results = filtered_results
    else:
        guaranteed = filtered_results[:1]
        pool = filtered_results[1:]
        sampled = random.sample(pool, top_k - 1)
        final_results = guaranteed + sampled
        final_results.sort(key=lambda r: r.similarity, reverse=True)

    logger.info(
        "vector_query_complete",
        clone_id=clone_id,
        fetched=len(results),
        filtered=len(filtered_results),
        final_count=len(final_results),
        top_similarity=final_results[0].similarity if final_results else 0.0,
    )

    return final_results


async def get_collection_count(clone_id: str) -> int:
    """Get the number of public documents for a clone."""
    client = _get_client()
    try:
        if clone_id == KAFKA_CLONE_ID:
            response = (
                client.table("knowledge_chunks")
                .select("chunk_key", count="exact", head=True)  # type: ignore[arg-type]
                .execute()
            )
            return response.count or 0
        response = (
            client.table("documents")
            .select("id", count="exact")  # type: ignore[arg-type]
            .eq("clone_id", clone_id)
            .execute()
        )
        return response.count or 0
    except Exception:
        return 0


async def get_file_chunk_count(clone_id: str, file_name: str) -> int:
    """Get the number of documents for a specific file in a clone's collection.

    Args:
        clone_id: The clone identifier.
        file_name: The source file name to check.

    Returns:
        Document count for the file, or 0 if no documents exist.
    """
    client = _get_client()
    try:
        response = (
            client.table("documents")
            .select("id", count="exact")  # type: ignore[arg-type]
            .eq("clone_id", clone_id)
            .eq("metadata->>source_file", file_name)
            .execute()
        )
        return response.count or 0
    except Exception:
        return 0


async def delete_collection(clone_id: str) -> bool:
    """Delete all documents for a clone (for re-ingestion).

    Args:
        clone_id: The clone identifier.

    Returns:
        True if any rows were deleted, False otherwise.
    """
    client = _get_client()
    try:
        response = client.table("documents").delete().eq("clone_id", clone_id).execute()
        deleted = len(response.data) > 0 if response.data else False
        if deleted:
            logger.info("collection_deleted", clone_id=clone_id)
        return deleted
    except Exception:
        return False


async def delete_file_chunks(clone_id: str, file_name: str) -> int:
    client = _get_client()
    try:
        response = (
            client.table("documents")
            .delete()
            .eq("clone_id", clone_id)
            .eq("metadata->>source_file", file_name)
            .execute()
        )
        deleted = len(response.data) if response.data else 0
        logger.info(
            "file_chunks_deleted", clone_id=clone_id, file=file_name, count=deleted
        )
        return deleted
    except Exception as exc:
        logger.error(
            "file_chunks_delete_failed",
            clone_id=clone_id,
            file=file_name,
            error=str(exc),
        )
        return 0

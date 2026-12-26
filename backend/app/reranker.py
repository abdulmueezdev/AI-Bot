"""Stage-2 passage reranker using Cloudflare Workers AI bge-reranker-base."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import httpx
import structlog

from app.config import get_settings
from app.vector_store import RetrievalResult

logger = structlog.get_logger(__name__)

RERANKER_TOP_K = 6
RERANKER_MAX_CANDIDATES = 40


def _is_public_candidate(candidate: RetrievalResult) -> bool:
    metadata = candidate.metadata
    return "user_id" not in metadata and not metadata.get("private")


def _candidate_text(candidate: RetrievalResult) -> str:
    header = candidate.metadata.get("context_header")
    if isinstance(header, str) and header.strip():
        return f"{header.strip()}\n{candidate.text}"
    return candidate.text


def _parse_ranked_indices(
    payload: Any, pool_size: int
) -> list[tuple[int, float]] | None:
    """Validate provider ranks strictly; reject duplicate or invalid indices."""
    if not isinstance(payload, dict) or payload.get("success") is not True:
        return None
    raw_result = payload.get("result")
    items = raw_result.get("response") if isinstance(raw_result, dict) else raw_result
    if not isinstance(items, list) or not items:
        return None

    seen: set[int] = set()
    parsed: list[tuple[int, float]] = []
    for entry in items:
        if not isinstance(entry, dict):
            return None
        idx = entry.get("id")
        score = entry.get("score")
        if type(idx) is not int or not (0 <= idx < pool_size) or idx in seen:
            return None
        if (
            not isinstance(score, (int, float))
            or isinstance(score, bool)
            or not math.isfinite(score)
        ):
            return None
        seen.add(idx)
        parsed.append((idx, float(score)))

    parsed.sort(key=lambda pair: (-pair[1], pair[0]))
    return parsed


async def rerank_passages(
    query: str,
    candidates: Sequence[RetrievalResult],
    *,
    top_k: int = RERANKER_TOP_K,
    timeout_seconds: float | None = None,
) -> list[RetrievalResult]:
    """Rerank public RRF candidates into top-k passages, falling back to RRF order."""
    pool = [c for c in candidates if _is_public_candidate(c)][:RERANKER_MAX_CANDIDATES]
    if not pool or top_k <= 0:
        return []

    effective_k = min(top_k, len(pool))
    fallback = list(pool[:effective_k])
    if not query.strip():
        return fallback

    settings = get_settings()
    account_id = settings.cloudflare_account_id.strip()
    api_token = settings.cloudflare_api_token.strip()
    if not account_id or not api_token:
        return fallback

    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{account_id}"
        f"/ai/run/{settings.cloudflare_reranker_model}"
    )
    timeout = httpx.Timeout(
        timeout_seconds if timeout_seconds is not None else settings.reranker_timeout_seconds
    )
    body = {
        "query": query,
        "contexts": [{"text": _candidate_text(c)} for c in pool],
        "top_k": effective_k,
    }

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                url,
                headers={"Authorization": f"Bearer {api_token}"},
                json=body,
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("reranker_failed", error_type=type(exc).__name__)
        return fallback

    ranked = _parse_ranked_indices(payload, len(pool))
    if ranked is None:
        logger.warning("reranker_malformed_response")
        return fallback

    results: list[RetrievalResult] = []
    used: set[int] = set()
    for rank, (idx, score) in enumerate(ranked[:effective_k], start=1):
        used.add(idx)
        candidate = pool[idx]
        results.append(
            RetrievalResult(
                text=candidate.text,
                similarity=score,
                metadata={
                    **candidate.metadata,
                    "rerank_score": score,
                    "rerank_rank": rank,
                    "retrieval_mode": "reranked",
                },
            )
        )

    if len(results) < effective_k:
        for idx, candidate in enumerate(pool):
            if idx in used:
                continue
            results.append(candidate)
            if len(results) >= effective_k:
                break

    return results

"""Stage-2 passage reranker using Cloudflare Workers AI bge-reranker-base."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any

import httpx
import structlog

from app.config import get_settings
from app.vector_store import RetrievalResult

logger = structlog.get_logger(__name__)

RERANKER_TOP_K = 6
RERANKER_MAX_CANDIDATES = 40

_STOPWORDS = frozenset(
    """a about am an and any are as at be been but by can could did do does for from
    had has have he her him his how i if in is it its me my of on or our she so that
    the their them there they this to us was we were what when where which who why
    will with would you your know tell say think please hi hey hello thanks thank
    ok okay bye very much just too such really more less like not no way
    answer answers reply replies respond write keep
    der die das den des dem ein eine und im ist von zu""".split()
)
_CORPUS_TERMS = frozenset(
    """kafka gregor samsa grete verwandlung metamorphosis socrates plato apology
    aristotle poetics apollo daphne bulfinch fable prague milena felice brod""".split()
)
# Batch 1 headers give the edition, often without the author's name.
_EDITIONS = {
    "aristotle": "poetics",
    "plato": "apology",
    "bulfinch": "fable",
    "kafka": "verwandlung",
    "metamorphosis": "verwandlung",
}


def _keywords(text: str) -> set[str]:
    """Extract distinct whole words, ignoring punctuation and conversational filler."""
    return set(re.findall(r"[^\W_]{2,}", text.casefold())) - _STOPWORDS


def should_skip_retrieval(query: str) -> bool:
    """Keep short turns out of public search unless they identify a corpus subject."""
    terms = _keywords(query)
    return len(terms) < 3 and terms.isdisjoint(_CORPUS_TERMS)


def _lexical_fallback(
    query: str, pool: Sequence[RetrievalResult], limit: int
) -> list[RetrievalResult]:
    """Keep RRF order among passages matching a named subject or a query keyword."""
    terms = _keywords(query)
    focus = terms & _CORPUS_TERMS or terms
    keywords = focus | {_EDITIONS[word] for word in focus if word in _EDITIONS}
    matches = []
    for candidate in pool:
        if not keywords.isdisjoint(_keywords(_candidate_text(candidate))):
            matches.append(candidate)
            if len(matches) == limit:
                break
    return matches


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
    """Return scored public evidence or keyword matches in RRF order on failure."""
    pool = [c for c in candidates if _is_public_candidate(c)][:RERANKER_MAX_CANDIDATES]
    if not pool or top_k <= 0 or not query.strip():
        return []

    effective_k = min(top_k, len(pool))

    settings = get_settings()
    account_id = settings.cloudflare_account_id.strip()
    api_token = settings.cloudflare_api_token.strip()
    if not account_id or not api_token:
        return _lexical_fallback(query, pool, effective_k)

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
        return _lexical_fallback(query, pool, effective_k)

    ranked = _parse_ranked_indices(payload, len(pool))
    if ranked is None:
        logger.warning("reranker_malformed_response")
        return _lexical_fallback(query, pool, effective_k)

    results: list[RetrievalResult] = []
    for rank, (idx, score) in enumerate(ranked[:effective_k], start=1):
        if score < settings.reranker_min_score:
            break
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

    return results

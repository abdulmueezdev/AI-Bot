"""Hybrid search and ranking metrics for judged passages."""

import json
import math
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol, TypedDict
from urllib.parse import urlsplit


class Passage(Protocol):
    @property
    def metadata(self) -> Mapping[str, object]: ...


def retrieval_scores(
    judgments: Mapping[str, Sequence[str]],
    results: Mapping[str, Sequence[Passage]],
) -> dict[str, float]:
    """Average across judged queries, counting absent rankings as misses."""
    if not judgments:
        raise ValueError("Missing relevance judgments")
    recall = reciprocal = 0.0
    for query, ids in judgments.items():
        if (
            not query.strip()
            or not ids
            or isinstance(ids, str)
            or any(not isinstance(key, str) or not key.strip() for key in ids)
        ):
            raise ValueError("Invalid relevance judgments")
        relevant = set(ids)
        seen: set[str] = set()
        hits = 0
        for passage in results.get(query, ()):
            key = passage.metadata.get("chunk_key")
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Missing passage chunk_key")
            if key in seen:
                continue
            seen.add(key)
            if key in relevant:
                if not hits and len(seen) <= 3:
                    reciprocal += 1 / len(seen)
                hits += 1
            if len(seen) == 5:
                break
        recall += hits / len(relevant)
    return {
        "recall_at_5": recall / len(judgments),
        "mrr_at_3": reciprocal / len(judgments),
    }


class RetrievalCase(TypedDict):
    prompt: str
    relevant: list[str]
    ranked: list[str]


def synthetic_retrieval(data: bytes) -> tuple[dict[str, float], int]:
    """Adapt locked rankings to the runtime RetrievalResult metadata interface."""
    cases: list[RetrievalCase] = json.loads(data)
    judgments = {case["prompt"]: case["relevant"] for case in cases}
    if len(judgments) != len(cases):
        raise ValueError("Duplicate retrieval query")
    rankings = {
        case["prompt"]: [
            SimpleNamespace(metadata={"chunk_key": key}) for key in case["ranked"]
        ]
        for case in cases
    }
    return retrieval_scores(judgments, rankings), len(cases)


def hybrid(path: Path) -> tuple[dict[str, list[str]], dict[str, list[SimpleNamespace]]]:
    """Query Supabase using operator judgments and corresponding 512d embeddings."""
    import httpx

    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_KEY", "").strip()
    if urlsplit(url).scheme != "https" or not urlsplit(url).hostname or not key:
        raise ValueError("Set SUPABASE_URL and SUPABASE_KEY for hybrid retrieval")
    cases = json.loads(path.read_bytes())
    if not isinstance(cases, list) or not cases:
        raise ValueError("Missing hybrid queries")
    judgments = {}
    for case in cases:
        if not isinstance(case, dict) or set(case) != {
            "prompt",
            "relevant",
            "embedding",
        }:
            raise ValueError("Invalid hybrid case")
        prompt, ids, vector = case["prompt"], case["relevant"], case["embedding"]
        if (
            not isinstance(prompt, str)
            or not prompt.strip()
            or prompt in judgments
            or not isinstance(ids, list)
            or not ids
            or any(not isinstance(k, str) or not k.strip() for k in ids)
            or not isinstance(vector, list)
            or len(vector) != 512
            or any(type(x) not in (int, float) or not math.isfinite(x) for x in vector)
        ):
            raise ValueError("Invalid hybrid query")
        judgments[prompt] = ids
    rankings = {}
    with httpx.Client(
        base_url=url, headers={"apikey": key, "Authorization": f"Bearer {key}"}
    ) as client:
        for case in cases:
            response = client.post(
                "/rest/v1/rpc/hybrid_search_kafka",
                json={
                    "query_text": case["prompt"],
                    "query_embedding": json.dumps(case["embedding"]),
                    "match_count": 5,
                },
            )
            rows = response.raise_for_status().json()
            if not isinstance(rows, list):
                raise ValueError("Invalid hybrid response")
            rankings[case["prompt"]] = [
                SimpleNamespace(metadata={"chunk_key": row["chunk_key"]})
                for row in rows
            ]
    return judgments, rankings

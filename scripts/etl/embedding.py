"""Quota-aware document embedding for reviewed, ordered ETL chunks."""

import json
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Any

from google import genai
from google.genai import errors, types

from chunks import Chunk

DEFAULT_DAILY_CHUNKS = 930


@dataclass
class State:
    revision: int
    requests: list[list[float]]
    offsets: dict[str, int]


class Checkpoint:
    """Use one Supabase row for all runs sharing the provider quota."""

    def __init__(self, client: Any):
        self.client = client

    def load(self) -> State:
        """Read the singleton, failing closed on missing state."""
        row = self.client.table("etl_checkpoint").select("revision,requests,offsets")
        return State(**row.single().execute().data)

    def save(self, state: State) -> None:
        """Stop stale workers before they can overwrite newer reservations."""
        data = asdict(state)
        data["revision"] += 1
        update = self.client.table("etl_checkpoint").update(data)
        if not update.eq("revision", state.revision).execute().data:
            raise RuntimeError("Checkpoint changed. Resume from stored progress.")
        state.revision += 1


def batch_text(rows: Sequence[Chunk], start: int, limit: int) -> tuple[list[str], int]:
    """Bound each request by UTF-8 bytes, conservatively allowing byte tokens."""
    texts: list[str] = []
    total = 0
    for row in rows[start : start + min(25, limit)]:
        text = f"{row.context_header}\n{row.content}"
        cost = len(text.encode()) + 8
        if total + cost > 30_000:
            if not texts:
                raise ValueError("Document exceeds minute budget")
            break
        texts.append(text)
        total += cost
    return texts, total


def reserve(
    state: State,
    cost: int,
    chunks: int,
    clock: Callable[[], float],
    sleep: Callable[[float], None],
) -> bool:
    """Charge attempts for a rolling day, waiting only for short limits."""
    while True:
        now = clock()
        state.requests = [r for r in state.requests if r[0] > now - 86400]
        if len(state.requests) >= 1000:
            return False
        ready = state.requests[-1][0] + 25 if state.requests else now
        recent = [r for r in state.requests if r[0] > now - 60]
        if sum(r[1] for r in recent) + cost > 30_000:
            ready = max(ready, recent[0][0] + 60)
        if ready <= now:
            state.requests.append([now, cost, chunks])
            return True
        sleep(ready - now)


def embed_documents(
    rows: Sequence[Chunk],
    sdk: genai.Client,
    checkpoint: Checkpoint,
    commit: Callable[[Sequence[Chunk], list[list[float]]], bool],
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    max_chunks_per_day: int = DEFAULT_DAILY_CHUNKS,
) -> int:
    """Return confirmed count. Resume with identical rows and an idempotent sink."""
    digest = sha256()
    for row in rows:
        digest.update(json.dumps(asdict(row), sort_keys=True).encode())
    key = digest.hexdigest()
    state = checkpoint.load()
    start = state.offsets.get(key, 0)
    if not 0 <= start <= len(rows):
        raise ValueError("Invalid checkpoint")
    while start < len(rows):
        cutoff = clock() - 86400
        # Legacy reservations did not record batch size.
        used = sum(
            int(r[2]) if len(r) > 2 else 25 for r in state.requests if r[0] > cutoff
        )
        remaining = max_chunks_per_day - used
        if remaining <= 0:
            break
        texts, cost = batch_text(rows, start, remaining)
        if not reserve(state, cost, len(texts), clock, sleep):
            break
        checkpoint.save(state)
        try:
            result = sdk.models.embed_content(
                model="gemini-embedding-001",
                contents=[types.Content(parts=[types.Part(text=t)]) for t in texts],
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_DOCUMENT",
                    output_dimensionality=512,
                    http_options=types.HttpOptions(
                        retry_options=types.HttpRetryOptions(attempts=1)
                    ),
                ),
            )
        except errors.APIError as exc:
            if exc.code == 429:
                break
            raise
        vectors = [item.values or [] for item in result.embeddings or []]
        if len(vectors) != len(texts) or any(
            len(v) != 512 or not all(map(math.isfinite, v)) for v in vectors
        ):
            raise ValueError("Expected one finite 512d embedding per document")
        end = start + len(texts)
        if not commit(rows[start:end], vectors):
            break
        state.offsets[key] = end
        checkpoint.save(state)
        start = end
    return start

"""Offline knowledge rows and pre-write capacity checks."""

import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from hashlib import sha256
from typing import TYPE_CHECKING

import tiktoken

if TYPE_CHECKING:
    from ingest_pre1924 import Source

MAX_ROWS = 25_000
MAX_BYTES = 200_000_000


@dataclass(frozen=True)
class Chunk:
    chunk_key: str
    domain: str
    era_year: int
    context_header: str
    content: str


def windows(text: str) -> Iterator[str]:
    """Yield body windows with exactly 50 shared tokens and no overlap-only tail."""
    encoding = tiktoken.get_encoding("cl100k_base")
    tokens = encoding.encode_ordinary(text)
    start = 0
    while start < len(tokens):
        if len(tokens) - start <= 450:
            yield encoding.decode(tokens[start:], errors="strict")
            return
        # A token can split a UTF-8 character at either edge of the overlap.
        for end in range(start + 450, start + 349, -1):
            try:
                body = encoding.decode(tokens[start:end], errors="strict")
                encoding.decode(tokens[end - 50 : end], errors="strict")
            except UnicodeDecodeError:
                continue
            yield body
            start = end - 50
            break
        else:
            raise ValueError("No UTF-8 boundary for 50-token overlap")


def chunks(source: "Source", text: str) -> Iterator[Chunk]:
    """Build rows from a reviewed source, preserving keys across corrections."""
    year = source.era_year
    if year is None or year > 1924:
        raise ValueError("Missing or out-of-range era")
    section = source.section or "Full text"
    header = (
        f"[Source: {source.edition} | Section: {section} | Era: {year} "
        f"| Domain: {source.domain}]"
    )
    for ordinal, body in enumerate(windows(text)):
        identity = json.dumps([source.source_id, source.section, ordinal])
        key = sha256(identity.encode()).hexdigest()
        yield Chunk(key, source.domain, year, header, body)


def storage_bytes(row_bytes: int, index_bytes: int) -> int:
    """Combine table and index footprints in bytes."""
    if any(type(n) is not int or n < 0 for n in (row_bytes, index_bytes)):
        raise ValueError("Expected nonnegative byte counts")
    return row_bytes + index_bytes


class Capacity:
    """Track committed keys and pending reservations from one storage snapshot."""

    def __init__(
        self, keys: Iterable[str], *, row_bytes: int, index_bytes: int
    ) -> None:
        self._keys = set(keys)
        self._used = storage_bytes(row_bytes, index_bytes)

    def reserve(self, key: str, *, row_bytes: int, index_bytes: int) -> bool:
        """Skip replays and raise before a projected addition crosses either cap."""
        if key in self._keys:
            return False
        if not row_bytes or not index_bytes:
            raise ValueError("Include projected row and index growth")
        projected = self._used + storage_bytes(row_bytes, index_bytes)
        if len(self._keys) >= MAX_ROWS or projected >= MAX_BYTES:
            raise OverflowError("Knowledge capacity reached")
        self._keys.add(key)
        self._used = projected
        return True

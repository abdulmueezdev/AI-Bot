from dataclasses import replace

import pytest
import tiktoken

from chunks import Capacity, MAX_BYTES, chunks, windows
from ingest_pre1924 import section_fixtures

SOURCE = replace(next(iter(section_fixtures())), section="Law", era_year=1924)


def test_identity_and_header() -> None:
    first, second = chunks(SOURCE, " word" * 451)
    assert first.context_header == (
        "[Source: britannica11/eb1911 | Section: Law | Era: 1924 | Domain: era_encyclopedia]"
    )
    assert first.era_year == 1924
    assert first.domain == SOURCE.domain
    assert first.chunk_key != second.chunk_key
    assert next(chunks(SOURCE, "corrected")).chunk_key == first.chunk_key
    for other in (replace(SOURCE, section="Science"), replace(SOURCE, source_id="new")):
        assert next(chunks(other, "corrected")).chunk_key != first.chunk_key
    for year in (None, 1925):
        with pytest.raises(ValueError):
            list(chunks(replace(SOURCE, era_year=year), "rejected"))


@pytest.mark.parametrize(
    "size,lengths",
    [
        (0, []),
        (349, [349]),
        (350, [350]),
        (450, [450]),
        (451, [450, 51]),
        (850, [450, 450]),
        (851, [450, 450, 51]),
    ],
)
def test_windows(size: int, lengths: list[int]) -> None:
    assert list(windows(" word" * size)) == [" word" * n for n in lengths]


def test_unicode_overlap() -> None:
    enc = tiktoken.get_encoding("cl100k_base")
    text = " word" * 449 + "🌍" + " other" * 99
    first, last = map(enc.encode, windows(text))
    assert 350 <= len(first) <= 450
    assert first[-50:] == last[:50]
    assert enc.decode(first + last[50:]) == text


def test_pending_and_resumed_limits() -> None:
    keys = {str(i) for i in range(24_999)}
    budget = Capacity(keys, row_bytes=MAX_BYTES - 101, index_bytes=50)
    with pytest.raises(OverflowError):
        budget.reserve("last", row_bytes=50, index_bytes=1)
    assert budget.reserve("last", row_bytes=49, index_bytes=1)
    assert not budget.reserve("last", row_bytes=49, index_bytes=1)
    resumed = Capacity(keys | {"last"}, row_bytes=100_000_000, index_bytes=50_000_000)
    for state in (budget, resumed):
        assert not state.reserve("0", row_bytes=10, index_bytes=10)
        with pytest.raises(OverflowError):
            state.reserve("extra", row_bytes=1, index_bytes=1)


def test_pending_bytes() -> None:
    state = Capacity([], row_bytes=0, index_bytes=0)
    assert state.reserve("one", row_bytes=MAX_BYTES - 30, index_bytes=10)
    with pytest.raises(OverflowError):
        state.reserve("two", row_bytes=10, index_bytes=10)
    with pytest.raises(ValueError):
        state.reserve("two", row_bytes=10, index_bytes=-10)

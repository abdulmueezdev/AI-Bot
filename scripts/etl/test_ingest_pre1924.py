from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import httpx
import pytest

from ingest_pre1924 import (
    CATALOG,
    KAFKA,
    Source,
    clone_sources,
    section_fixtures,
    select,
)


def fixture(path: Path, raw: bytes) -> Source:
    """Pin a synthetic later edition of an earlier text."""
    path.write_bytes(raw)
    return Source(
        "sample",
        KAFKA,
        "Test edition",
        "Test translator",
        1930,
        1922,
        "Original fixture",
        str(path),
        sha256(raw).hexdigest(),
    )


def test_local_and_remote(tmp_path: Path) -> None:
    raw = b"=== METADATA ===\nera_year: 1922\n=== END METADATA ===\nBody"
    local = fixture(tmp_path / "sample.txt", raw)
    remote = replace(local, location="https://fixture.invalid/test", source_id="remote")
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=raw))
    with httpx.Client(transport=transport) as client:
        docs, counts = select(
            [local, remote, local],
            lambda url: client.get(url).raise_for_status().content,
        )
    assert docs == [(local, "Body"), (remote, "Body")]
    assert counts == {"accepted": 2, "duplicate": 1}
    assert select([remote])[1] == {"offline": 1}


@pytest.mark.parametrize(
    ("raw", "reason"),
    [
        (b" ", "empty"),
        (b"\xff", "bad_encoding"),
        (
            b"=== METADATA ===\nera_year: 1925\n=== END METADATA ===\nBody",
            "era_conflict",
        ),
    ],
)
def test_invalid_text(tmp_path: Path, raw: bytes, reason: str) -> None:
    assert select([fixture(tmp_path / "sample.txt", raw)]) == ([], {reason: 1})


def test_provenance(tmp_path: Path) -> None:
    path = tmp_path / "sample.txt"
    source = fixture(path, b"Body")
    path.write_bytes(b"Changed translation")
    assert select(
        [
            source,
            replace(source, era_year=1925),
            replace(source, era_year=None),
            replace(source, rights_evidence=""),
            replace(source, attribution=""),
            replace(source, edition=""),
            replace(source, reviewed_sha256=""),
        ]
    ) == ([], {"later_content": 1, "undated": 1, "unverified": 5})
    assert select([]) == ([], {"empty": 1})
    assert select(CATALOG) == ([], {"unverified": len(CATALOG)})


def test_clone_quarantine(tmp_path: Path) -> None:
    for name in ("original_corpus_done", "notebookllm"):
        (tmp_path / name).mkdir()
    for name in (
        "original_corpus_done/book.txt",
        "diaries.txt",
        "index.json",
        "kafka-reads-plato.md",
        "notebookllm/kafka-reads-plato.txt",
    ):
        (tmp_path / name).write_text("Body")
    sources = list(clone_sources(tmp_path))
    assert [row.source_id for row in sources] == ["clone/kafka-reads-plato"] * 2
    assert select(sources)[1] == {"unverified": 2}


def test_reviewed_sections() -> None:
    rows = list(section_fixtures())
    accepted, counts = select(rows)
    assert counts == {
        "accepted": 12,
        "excluded": 1,
        "invalid_section": 1,
        "unknown_topic": 1,
    }
    assert {(s.edition, s.era_year, s.topics, body) for s, body in accepted} == {
        (edition, year, (topic,), "A synthetic encyclopedia section.")
        for edition, year in [
            ("britannica11/eb1911", 1911),
            ("Britannica 12th supplement", 1922),
        ]
        for topic in [
            "Technology",
            "Science",
            "Philosophy",
            "Classical History",
            "Law",
            "Central Europe",
        ]
    }


def test_section_rejections() -> None:
    row = next(iter(section_fixtures()))
    assert select(
        [
            replace(row, section="Science / RACIAL-ethnography"),
            replace(row, topics=("Law", "Racial Ethnography")),
            replace(row, topics=()),
            replace(row, topics=("Law", "Other")),
            replace(row, edition="Unknown"),
            replace(row, publication_year=1922),
            replace(row, era_year=1912),
            replace(row, era_year=1925),
            replace(row, era_year=None),
            replace(row, reviewed_sha256="wrong"),
            replace(row, rights_evidence=""),
        ]
    ) == (
        [],
        {
            "excluded": 2,
            "unknown_topic": 2,
            "invalid_section": 2,
            "era_conflict": 1,
            "later_content": 1,
            "undated": 1,
            "unverified": 2,
        },
    )

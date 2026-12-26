"""Offline source review. Run with --dry-run, optionally adding --fixtures."""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
from app.corpus_text import eligible_text, metadata_header  # noqa: E402

CLONE = BACKEND / "clones/alucard/data"


@dataclass(frozen=True)
class Source:
    source_id: str
    domain: str
    edition: str
    attribution: str
    publication_year: int | None
    era_year: int | None
    rights_evidence: str
    location: str
    # Only pin bytes after checking the edition, translation and complete content.
    reviewed_sha256: str = ""


KAFKA = "kafka_canon"
CLASSICAL = "classical_antiquity"
CATALOG = (
    Source(
        "castle-muir",
        KAFKA,
        "The Castle, Standard Ebooks candidate",
        "Franz Kafka, Willa and Edwin Muir",
        1930,
        1922,
        "",
        "castle.txt",
    ),
    Source(
        "metamorphosis-johnston",
        KAFKA,
        "Metamorphosis, Johnston translation",
        "Franz Kafka, Ian Johnston",
        None,
        1915,
        "",
        "metamorphosis.txt",
    ),
    Source(
        "verwandlung-de",
        KAFKA,
        "Die Verwandlung, German original",
        "Franz Kafka",
        1915,
        1915,
        "US public domain by 1915 publication",
        "https://www.gutenberg.org/cache/epub/22367/pg22367.txt",
    ),
    Source(
        "kafka-org",
        KAFKA,
        "German works, kafka.org",
        "Franz Kafka",
        None,
        None,
        "",
        "https://kafka.org/",
    ),
    Source(
        "apology-jowett",
        CLASSICAL,
        "Apology of Socrates, Dialogues 3rd ed.",
        "Plato, Benjamin Jowett",
        1892,
        -399,
        "US public domain by 1892 publication",
        "apology.txt",
    ),
    Source(
        "poetics-butcher",
        CLASSICAL,
        "Poetics, 4th ed.",
        "Aristotle, S. H. Butcher",
        1907,
        -335,
        "US public domain by 1907 publication",
        "poetics.txt",
    ),
    Source(
        "theogony",
        CLASSICAL,
        "Theogony, Loeb",
        "Hesiod, Hugh G. Evelyn-White",
        1914,
        -700,
        "US public domain by 1914 publication",
        "theogony.txt",
    ),
    Source(
        "apollo",
        CLASSICAL,
        "The Age of Fable, Apollo and Daphne",
        "Thomas Bulfinch",
        1855,
        1855,
        "US public domain by 1855 publication",
        "apollo.txt",
    ),
)


def clone_sources(root: Path) -> Iterable[Source]:
    """Inventory clean clone candidates without inferring rights from filenames."""
    for folder in (root, root / "notebookllm"):
        for path in sorted(folder.glob("*")):
            if eligible_text(path) and path.is_file() and not path.is_symlink():
                yield Source(
                    f"clone/{path.stem}",
                    KAFKA,
                    path.name,
                    "",
                    None,
                    None,
                    "",
                    str(path),
                )


def select(
    sources: Iterable[Source], fetch: Callable[[str], bytes] | None = None
) -> tuple[list[tuple[Source, str]], Counter[str]]:
    """Return reviewed bodies and aggregate verdicts. Remote reads require a fetcher."""
    accepted: list[tuple[Source, str]] = []
    counts: Counter[str] = Counter()
    seen: set[str] = set()
    for source in sources:
        if source.era_year is not None and source.era_year > 1924:
            counts["later_content"] += 1
            continue
        if (
            not all(
                field.strip()
                for field in (
                    source.source_id,
                    source.edition,
                    source.attribution,
                    source.rights_evidence,
                    source.reviewed_sha256,
                )
            )
            or not source.publication_year
            or source.domain not in {KAFKA, CLASSICAL}
        ):
            counts["unverified"] += 1
            continue
        if source.era_year is None:
            counts["undated"] += 1
            continue
        try:
            if source.location.startswith("https://"):
                if fetch is None:
                    counts["offline"] += 1
                    continue
                raw = fetch(source.location)
            else:
                raw = Path(source.location).read_bytes()
            text = raw.decode("utf-8-sig").strip()
        except UnicodeDecodeError:
            counts["bad_encoding"] += 1
            continue
        except (OSError, httpx.HTTPError):
            counts["unavailable"] += 1
            continue
        if sha256(raw).hexdigest() != source.reviewed_sha256:
            counts["unverified"] += 1
            continue
        meta = metadata_header(text)
        if meta is not None:
            text = text.partition("=== END METADATA ===")[2].strip()
            if "era_year" in meta and meta["era_year"] != str(source.era_year):
                counts["era_conflict"] += 1
                continue
        if not text:
            counts["empty"] += 1
        elif source.source_id in seen:
            counts["duplicate"] += 1
        else:
            seen.add(source.source_id)
            accepted.append((source, text))
            counts["accepted"] += 1
    if not counts:
        counts["empty"] += 1
    return accepted, counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", required=True)
    parser.add_argument("--fixtures", action="store_true")
    args = parser.parse_args()
    candidates = [*CATALOG, *clone_sources(CLONE)]
    if args.fixtures:
        candidates = [
            Source(
                "sample",
                KAFKA,
                "Synthetic",
                "Project fixture",
                2026,
                1922,
                "Original test text",
                str(Path(__file__).with_name("sample.txt")),
                "53c20e6fa6e75b440f07e4cc2e91177bcacdccb08388dd94dd4fcc4dd48b2165",
            )
        ]
    print(json.dumps(select(candidates)[1], sort_keys=True))

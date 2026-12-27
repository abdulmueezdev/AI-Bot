"""Review local sources or resume a reviewed CPU ingestion run."""

import json
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path

import httpx
from chunks import chunks, storage_bytes
from storage import arguments, ingest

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
    section: str = ""
    topics: tuple[str, ...] = ()


KAFKA = "kafka_canon"
CLASSICAL = "classical_antiquity"
ENCYCLOPEDIA = "era_encyclopedia"
EDITIONS = {"britannica11/eb1911": 1911, "Britannica 12th supplement": 1922}
POLICY = json.loads(Path(__file__).with_name("topics.json").read_text(encoding="utf-8"))


def section_rejection(source: Source) -> str | None:
    """Check one reviewed section per manifest row before fetching bytes."""
    year = EDITIONS.get(source.edition)
    if not year or year != source.publication_year or not source.section.strip():
        return "invalid_section"
    if source.era_year is None or not 1 <= source.era_year <= year:
        return "era_conflict"
    for label in (source.section, *source.topics):
        normalized = " ".join(re.findall(r"[a-z]+", label.casefold()))
        if any(term.casefold() in normalized for term in POLICY["excluded"]):
            return "excluded"
    if not source.topics or any(t not in POLICY["allowed"] for t in source.topics):
        return "unknown_topic"
    return None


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
            or source.domain not in {KAFKA, CLASSICAL, ENCYCLOPEDIA}
        ):
            counts["unverified"] += 1
            continue
        if source.era_year is None:
            counts["undated"] += 1
            continue
        if source.domain == ENCYCLOPEDIA:
            reason = section_rejection(source)
            if reason:
                counts[reason] += 1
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


def section_fixtures() -> Iterable[Source]:
    """Exercise both editions and rejected metadata without network access."""
    sections = []
    for edition, year in EDITIONS.items():
        for topic in POLICY["allowed"]:
            sample = Source(
                f"{year}-{topic}",
                ENCYCLOPEDIA,
                edition,
                "Project fixture",
                year,
                year,
                "Original test text",
                str(Path(__file__).with_name("section.txt")),
                "77d579a1b7d82c493cce7ba55da57b095c4d8abd10ba63f3dcdd0f2cd3740dea",
                topic,
                (topic,),
            )
            sections.append(sample)
    yield from sections
    sample = sections[0]
    yield replace(sample, source_id="mixed", topics=("Science", "Colonial Ethnography"))
    yield replace(sample, source_id="missing", section="")
    yield replace(sample, source_id="unknown", topics=("Politics",))


def main(argv: list[str] | None = None) -> int:
    """Print aggregate review and progress counts. Exit 2 for pending rows."""
    args = arguments(argv, __doc__)
    candidates = [*CATALOG, *clone_sources(CLONE)]
    if args.manifest:
        candidates = [Source(**item) for item in json.loads(args.manifest.read_text())]
    elif args.fixtures:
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
            ),
            *section_fixtures(),
        ]
    reviewed, counts = select(candidates)
    rows = [row for source, text in reviewed for row in chunks(source, text)]
    counts["skipped"] = len(candidates) - len(reviewed)
    counts["chunks"] = len(rows)
    if args.resume and counts["skipped"] and not args.allow_skipped:
        print(json.dumps(counts, sort_keys=True))
        return 2
    if args.resume and rows:
        counts["confirmed"] = ingest(rows, storage_bytes(args.row_bytes, args.index_bytes), args.max_chunks_per_day)
        counts["pending"] = len(rows) - counts["confirmed"]
    print(json.dumps(counts, sort_keys=True))
    return 2 if counts["pending"] else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Pin local source bytes after curator review."""

import argparse
import json
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path

from ingest_pre1924 import Source, select


def build(metadata: Path, output: Path) -> None:
    """Validate the complete metadata array before writing a stable manifest."""
    records = json.loads(metadata.read_text(encoding="utf-8"))
    if (
        not isinstance(records, list)
        or not records
        or metadata.resolve() == output.resolve()
    ):
        raise ValueError("Expected a nonempty metadata array and separate output")
    sources = []
    for record in records:
        source = Source(**record)
        if (
            type(source.publication_year) is not int
            or source.publication_year <= 0
            or type(source.era_year) is not int
            or not 1 <= source.era_year <= 1924
            or not isinstance(source.topics, (list, tuple))
            or not all(isinstance(topic, str) for topic in source.topics)
            or not isinstance(source.section, str)
            or not isinstance(source.location, str)
        ):
            raise ValueError("Invalid source metadata")
        path = Path(source.location)
        if not path.is_file() or path.resolve() == output.resolve():
            raise ValueError("Expected a separate local source file")
        digest = sha256(path.read_bytes()).hexdigest()
        if source.reviewed_sha256 not in ("", digest):
            raise ValueError("Reviewed digest mismatch")
        sources.append(replace(source, reviewed_sha256=digest))
    accepted, counts = select(sources)
    if len(accepted) != len(sources):
        raise ValueError(f"Rejected source metadata or bytes {dict(counts)}")
    rows = [asdict(source) for source in sorted(sources, key=lambda s: s.source_id)]
    output.write_text(
        json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def main(argv: list[str] | None = None) -> int:
    """Build a reviewed manifest without contacting remote services."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    parser.add_argument("--output", type=Path, default=Path("reviewed.json"))
    args = parser.parse_args(argv)
    try:
        build(args.metadata, args.output)
    except (OSError, ValueError, TypeError, AttributeError):
        parser.error("Check source metadata, local files, rights and reviewed digests")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

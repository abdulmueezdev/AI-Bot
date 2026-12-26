"""Shared clone text selection and metadata parsing."""

from pathlib import Path


def eligible_text(path: Path) -> bool:
    """Check a clone filename against the ingestion quarantine."""
    quarantine_keywords = [
        "metamorphosis",
        "trial",
        "letter",
        "diaries",
        "parables",
        "biography",
        "short_stories",
    ]
    return path.suffix.lower() in {".txt", ".md"} and (
        path.name.startswith("kafka-reads-")
        or not any(word in path.name.lower() for word in quarantine_keywords)
    )


def metadata_header(content: str) -> dict[str, str] | None:
    """Read key/value fields from a decoded clone document."""
    start_idx = content.find("=== METADATA ===")
    if start_idx == -1:
        return None

    end_idx = content.find("=== END METADATA ===", start_idx)
    if end_idx == -1:
        return None

    meta_block = content[start_idx + len("=== METADATA ===") : end_idx].strip()
    metadata = {}
    for line in meta_block.split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            metadata[k.strip()] = v.strip()
    return metadata

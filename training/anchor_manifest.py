"""Strict Kafka anchor manifest schema."""

import json
from collections.abc import Callable


def unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Reject ambiguous provenance in JSON objects."""
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate field")
    return fields


def parse_manifest(manifest: bytes) -> list[dict[str, str]]:
    """Validate provenance and replay eligibility independently of the review pin."""
    try:
        data = json.loads(manifest, object_pairs_hook=unique_fields)
    except (ValueError, RecursionError):
        raise ValueError("Invalid anchor manifest") from None
    if (
        not isinstance(data, dict)
        or set(data) != {"author", "human_authored", "anchors"}
        or data.get("author") != "Franz Kafka"
        or data.get("human_authored") is not True
        or not isinstance(data.get("anchors"), list)
    ):
        raise ValueError("Invalid anchor provenance")

    rows: list[dict[str, str]] = data["anchors"]
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"source", "prompt", "completion"}:
            raise ValueError("Invalid anchor")
    return rows


def distinct_anchors(
    manifest: bytes, required: int, answers: set[str], suspect: Callable[[str], bool]
) -> list[tuple[str, str]]:
    """Deduplicate completions and reject unsafe or incomplete rows."""
    rows = parse_manifest(manifest)
    replay = []
    for row in rows:
        if any(
            not isinstance(v, str) or not v.strip() or suspect(v) for v in row.values()
        ):
            raise ValueError("Invalid anchor text")
        completion = row["completion"].strip()
        key = " ".join(completion.split())
        if key not in answers:
            answers.add(key)
            replay.append((row["prompt"].strip(), completion))
    if len(replay) < required:
        raise ValueError("Insufficient distinct anchors")
    return replay[:required]

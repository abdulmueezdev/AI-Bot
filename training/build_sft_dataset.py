"""Build CPU-only SFT splits from curated JSONL into a new directory."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import chain
from pathlib import Path
from typing import Any

MANIFEST = (
    ("persona_dialogue", 45),
    ("letters", 25),
    ("diaries", 15),
    ("literary_qa", 5),
    ("character_llm_protective", 10),
)
LABELS = dict(MANIFEST)
SPLITS = ("train", "val", "test")
Row = dict[str, Any]


def required_text(value: object, field: str) -> str:
    """Return trimmed text or reject missing fields."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"missing {field}")
    return value.strip()


def content_hash(row: Row) -> str:
    """Hash validated turns independently of provenance and category."""
    messages = row.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("missing messages")
    turns = []
    expected = "user"
    for i, message in enumerate(messages):
        if not isinstance(message, dict) or set(message) != {"role", "content"}:
            raise ValueError("invalid message")
        role = message["role"]
        if i == 0 and role == "system":
            expected = "user"
        elif role == expected:
            expected = "assistant" if role == "user" else "user"
        else:
            raise ValueError("invalid role order")
        turns.append((role, required_text(message["content"], "content")))
    if turns[-1][0] != "assistant":
        raise ValueError("missing assistant reply")
    return hashlib.sha256(json.dumps(turns).encode()).hexdigest()


def validate_splits(splits: dict[str, list[Row]]) -> None:
    """Check split ownership, content integrity and corpus-wide quotas."""
    if set(splits) != set(SPLITS) or not all(splits.values()):
        raise ValueError("expected nonempty train, val and test")
    owners: dict[str, str] = {}
    hashes: set[str] = set()
    counts: Counter[str] = Counter()
    for name, rows in splits.items():
        for row in rows:
            source = required_text(row.get("source_id"), "source_id")
            if owners.setdefault(source, name) != name:
                raise ValueError("source overlap")
            if (
                not isinstance(row.get("category"), str)
                or row["category"] not in LABELS
            ):
                raise ValueError("invalid category")
            counts[row["category"]] += 1
            digest = content_hash(row)
            if digest != row.get("sha256"):
                raise ValueError("content hash mismatch")
            if digest in hashes:
                raise ValueError("duplicate content")
            hashes.add(digest)
    if counts["character_llm_protective"] < 150:
        raise ValueError("need at least 150 protective scenes")
    for label, percent in MANIFEST:
        if counts[label] * 100 != len(hashes) * percent:
            raise ValueError("incorrect category mix")


def build_splits(rows: list[Row]) -> dict[str, list[Row]]:
    """Partition stable hash-ordered sources, reserving a tenth per holdout."""
    groups: dict[str, list[Row]] = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid example")
        source = required_text(row.get("source_id"), "source_id")
        if set(row) != {"source_id", "category", "messages"}:
            raise ValueError("expected source_id, category and messages")
        groups[source].append(dict(row, source_id=source, sha256=content_hash(row)))
    sources = sorted(groups, key=lambda key: hashlib.sha256(key.encode()).digest())
    size = max(1, len(sources) // 10)
    partitions = sources[2 * size :], sources[:size], sources[size : 2 * size]
    splits = {}
    for name, keys in zip(SPLITS, partitions, strict=True):
        examples = chain.from_iterable(groups[key] for key in keys)
        splits[name] = sorted(examples, key=lambda row: row["sha256"])
    validate_splits(splits)
    return splits


def main() -> None:
    """Write validated JSONL splits and report counts without example text."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        with args.corpus.open(encoding="utf-8") as stream:
            splits = build_splits([json.loads(line) for line in stream])
        args.output.mkdir(parents=True)
        for name, rows in splits.items():
            with (args.output / f"{name}.jsonl").open("w", encoding="utf-8") as out:
                for row in rows:
                    print(json.dumps(row, sort_keys=True, ensure_ascii=False), file=out)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps({name: len(rows) for name, rows in splits.items()}))


if __name__ == "__main__":
    main()

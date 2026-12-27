"""Run python -m training.prepare_sft_corpus CONFIG.json NEW_DIR on CPU.

CONFIG is {"sources": [{"path": "relative.jsonl"}, ...]}. For approved public
Hub datasets use {"dataset": "owner/name", "revision": "<40 hex commit>",
"split": "train", "approved": true} with the optional datasets package.
Each record needs source_id, category, messages (builder format), reviewed
and character_passed (both true), and content_date (YYYY-MM-DD before 1924-06-01).
Config and record order determine priority. Only protective user prompts
may mention future events. Join provenance.jsonl to corpus.jsonl by source_id.
"""

import argparse
import json
import re
from collections import Counter
from collections.abc import Iterable
from datetime import date
from importlib import import_module
from pathlib import Path

from backend.app.temporal_guard import check_temporal_boundary
from training.build_sft_dataset import (
    MANIFEST,
    Row,
    build_splits,
    content_hash,
    required_text,
)

QUOTAS = {label: percent * 30 for label, percent in MANIFEST}
FIELDS = {
    "source_id",
    "category",
    "messages",
    "reviewed",
    "character_passed",
    "content_date",
}
BREAKS_CHARACTER = re.compile(
    r"\b(?:as an? (?:ai|assistant)|(?:i am|i['’]m) an? (?:ai|bot)|language model|chatgpt)\b",
    re.I,
)


def sources(config: Path) -> list[Row]:
    """Validate all descriptors before opening any dataset."""
    data = json.loads(config.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"sources"}:
        raise ValueError("invalid config")
    items = data["sources"]
    if not isinstance(items, list) or not items:
        raise ValueError("missing sources")
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("invalid source")
        if set(item) == {"path"}:
            required_text(item["path"], "path")
        elif (
            set(item) != {"dataset", "revision", "split", "approved"}
            or item["approved"] is not True
            or not re.fullmatch(
                r"[\w-]+/[\w.-]+", required_text(item["dataset"], "dataset")
            )
            or not re.fullmatch(
                "[0-9a-f]{40}", required_text(item["revision"], "revision")
            )
            or not re.fullmatch(r"[\w-]+", required_text(item["split"], "split"))
            or any(v != v.strip() for v in item.values() if isinstance(v, str))
        ):
            raise ValueError("invalid or unapproved dataset")
    return items


def records(root: Path, source: Row) -> Iterable[object]:
    """Stream local lines or an explicitly pinned public dataset."""
    if "path" in source:
        with (root / source["path"]).open("rb") as stream:
            for line in stream:
                try:
                    yield json.loads(line.decode())
                except ValueError:
                    yield None
    else:
        yield from import_module("datasets").load_dataset(
            source["dataset"],
            revision=source["revision"],
            split=source["split"],
            token=False,
            streaming=True,
            trust_remote_code=False,
        )


def candidate(raw: object) -> tuple[Row, str]:
    """Project reviewed rows to the strict builder schema or raise a safe reason."""
    if not isinstance(raw, dict) or set(raw) != FIELDS:
        raise ValueError("malformed")
    if raw["reviewed"] is not True:
        raise ValueError("unreviewed")
    label = raw["category"]
    stamp = raw["content_date"]
    if not isinstance(label, str) or label not in QUOTAS or not isinstance(stamp, str):
        raise ValueError("malformed")
    try:
        day = date.fromisoformat(stamp)
        source_id = required_text(raw["source_id"], "source_id")
        digest = content_hash(raw)
        json.dumps(raw, ensure_ascii=False).encode()
    except ValueError:
        raise ValueError("malformed") from None
    if day.isoformat() != stamp:
        raise ValueError("malformed")
    if day >= date(1924, 6, 1):
        raise ValueError("temporal")
    if raw["character_passed"] is not True:
        raise ValueError("character")
    for turn in raw["messages"]:
        if turn["role"] == "user" and label == "character_llm_protective":
            continue
        if check_temporal_boundary(turn["content"]).triggered:
            raise ValueError("temporal")
        if turn["role"] == "assistant" and BREAKS_CHARACTER.search(turn["content"]):
            raise ValueError("character")
    return dict(source_id=source_id, category=label, messages=raw["messages"]), digest


def assemble(config: Path, output: Path) -> dict[str, dict[str, int]]:
    """Count rejected records and validate all splits before creating output."""
    selected: dict[str, list[tuple[Row, Row]]] = {label: [] for label in QUOTAS}
    counts: Counter[str] = Counter()
    rejected: Counter[str] = Counter()
    ids: set[str] = set()
    hashes: set[str] = set()
    for source in sources(config):
        for index, raw in enumerate(records(config.parent, source), 1):
            try:
                row, digest = candidate(raw)
            except ValueError as error:
                rejected[str(error)] += 1
                continue
            key, label = row["source_id"], row["category"]
            if key in ids or digest in hashes:
                rejected["duplicate"] += 1
            elif counts[label] >= QUOTAS[label]:
                rejected["surplus"] += 1
            else:
                assert isinstance(raw, dict)
                ids.add(key)
                hashes.add(digest)
                counts[label] += 1
                origin = dict(
                    source_id=key,
                    source=source,
                    record=index,
                    content_date=raw["content_date"],
                    sha256=digest,
                )
                selected[label].append((row, origin))
    report = {"accepted": dict(counts), "rejected": dict(rejected)}
    if counts != QUOTAS:
        raise ValueError("quota shortfall " + json.dumps(report, sort_keys=True))
    rows, origins = zip(
        *(pair for group in selected.values() for pair in group), strict=True
    )
    build_splits(list(rows))
    output.mkdir(parents=True)
    for name, entries in (("provenance", origins), ("corpus", rows)):
        with (output / f"{name}.jsonl").open("x", encoding="utf-8") as stream:
            for entry in entries:
                print(json.dumps(entry, sort_keys=True), file=stream)
    return report


def main() -> None:
    """Report aggregate counts without logging input records or provider errors."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(assemble(args.config, args.output), sort_keys=True))
    except ValueError as error:
        if str(error).startswith("quota shortfall "):
            parser.error(str(error))
        parser.error("invalid configuration or source")
    except Exception:
        parser.error("cannot load sources or write new output directory")


if __name__ == "__main__":
    main()

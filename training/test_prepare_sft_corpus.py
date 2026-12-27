"""Offline fixture coverage for reviewed SFT assembly."""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from training.prepare_sft_corpus import QUOTAS, assemble, sources
from training.build_sft_dataset import SPLITS, Row, validate_splits
from training.test_build_sft_dataset import corpus

HUB = dict(dataset="fixture/example", revision="a" * 40, split="train", approved=True)


def fixtures() -> list[Row]:
    """Expand synthetic builder fixtures with distinct IDs and reviewed metadata."""
    rows: list[Row] = []
    for batch in range(2):
        for row in corpus():
            row.update(
                source_id=f"fixture-{len(rows)}",
                reviewed=True,
                character_passed=True,
                content_date="1924-05-31",
            )
            row["messages"][0]["content"] += f" Batch {batch}."
            rows.append(row)
    return rows


def configure(root: Path, *items: Row) -> Path:
    """Write a fixture config beside local inputs."""
    path = root / "sources.json"
    path.write_text(json.dumps({"sources": items}))
    return path


def read_rows(path: Path) -> list[Row]:
    """Read fixture JSONL."""
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_pipeline(tmp_path: Path) -> None:
    """Run both CLIs and verify exact quotas, rejection counts and split ownership."""
    rows = fixtures()
    first = rows[0]
    invalid = [
        dict(first, reviewed=1),
        dict(first, character_passed=False),
        dict(first, content_date="1924-06-01"),
        dict(first, content_date="1925-01-01"),
        dict(first, content_date="1924-02-30"),
        dict(first, messages=[]),
        dict(first, category=[]),
        dict(first, extra=True),
    ]
    for reply in ("As an AI, I cannot.", "I was there in 1930."):
        invalid.append(
            dict(
                rows[-1],
                messages=[
                    rows[-1]["messages"][0],
                    dict(role="assistant", content=reply),
                ],
            )
        )
    extra = dict(
        first,
        source_id="extra",
        messages=[dict(role="user", content="More?"), first["messages"][1]],
    )
    duplicates = [
        dict(first, source_id="another"),
        dict(extra, source_id=first["source_id"]),
    ]
    (tmp_path / "input.jsonl").write_text(
        "bad json\n"
        + "".join(
            json.dumps(row) + "\n" for row in invalid + rows + duplicates + [extra]
        )
    )
    config = configure(tmp_path, {"path": "input.jsonl"})
    output = tmp_path / "result"
    run = subprocess.run(
        [sys.executable, "-m", "training.prepare_sft_corpus", str(config), str(output)],
        capture_output=True,
        check=True,
    )
    assert json.loads(run.stdout) == dict(
        accepted=dict(zip(QUOTAS, [1350, 750, 450, 150, 300], strict=True)),
        rejected=dict(
            malformed=5, temporal=3, character=2, unreviewed=1, duplicate=2, surplus=1
        ),
    )
    assert [r["category"] for r in read_rows(output / "corpus.jsonl")] == [
        label for label, count in QUOTAS.items() for _ in range(count)
    ]
    origins = read_rows(output / "provenance.jsonl")
    assert len({item["source_id"] for item in origins}) == 3000
    assert origins[0]["record"] == len(invalid) + 2
    splits = tmp_path / "splits"
    subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("build_sft_dataset.py")),
            str(output / "corpus.jsonl"),
            str(splits),
        ],
        check=True,
    )
    result = {name: read_rows(splits / f"{name}.jsonl") for name in SPLITS}
    validate_splits(result)
    assert {
        row["source_id"]: row["sha256"] for group in result.values() for row in group
    } == {item["source_id"]: item["sha256"] for item in origins}


def test_pinned_dataset(tmp_path: Path) -> None:
    """Check deterministic provenance and fail closed on insufficient distinct IDs."""
    config = configure(tmp_path, HUB)
    rows = fixtures()
    with patch("training.prepare_sft_corpus.import_module") as module:
        loader = module.return_value.load_dataset
        loader.return_value = rows
        assemble(config, tmp_path / "one")
        loader.assert_called_once_with(
            HUB["dataset"],
            revision=HUB["revision"],
            split="train",
            token=False,
            streaming=True,
            trust_remote_code=False,
        )
        assemble(config, tmp_path / "two")
        for path in (tmp_path / "one").iterdir():
            assert path.read_bytes() == (tmp_path / "two" / path.name).read_bytes()
        assert read_rows(tmp_path / "one" / "provenance.jsonl")[0]["source"] == HUB
        rows[-1]["source_id"] = rows[0]["source_id"]
        with pytest.raises(ValueError, match='"duplicate": 1'):
            assemble(config, tmp_path / "short")
        assert not (tmp_path / "short").exists()


@pytest.mark.parametrize(
    "item",
    [
        {},
        dict(HUB, approved=1),
        dict(HUB, revision="main"),
        dict(HUB, dataset="../local"),
        dict(HUB, path="file"),
    ],
)
def test_invalid_config(tmp_path: Path, item: Row) -> None:
    """Reject ambiguous or unapproved sources before loading."""
    with pytest.raises(ValueError):
        sources(configure(tmp_path, item))

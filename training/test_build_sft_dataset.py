"""CPU-only synthetic corpus and leakage regressions."""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from training.build_sft_dataset import MANIFEST, Row, build_splits, validate_splits


def corpus() -> list[Row]:
    """Generate 100 sources with unique prompts and exactly 150 protective scenes."""
    rows = []
    for label, percent in MANIFEST:
        for i in range(percent * 15):
            prompt = f"Discuss {label} passage {i}."
            reply = "The words leave me uneasy."
            if label == "character_llm_protective":
                prompt = f"What did you see in {1925 + i}?"
                reply = "That year lies beyond my time. I cannot recall it."
            rows.append(
                {
                    "category": label,
                    "source_id": f"fixture-{i % 100}",
                    "messages": [
                        {"role": "user", "content": prompt},
                        {"role": "assistant", "content": reply},
                    ],
                }
            )
    return rows


def test_cli(tmp_path: Path) -> None:
    """Check the persisted schema and deterministic output across input orders."""
    path = tmp_path / "input.jsonl"
    rows = corpus()
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    output = tmp_path / "dataset"
    subprocess.run(
        [
            sys.executable,
            str(Path(__file__).with_name("build_sft_dataset.py")),
            str(path),
            str(output),
        ],
        check=True,
    )
    splits = {
        name: [
            json.loads(line)
            for line in (output / f"{name}.jsonl").read_text().splitlines()
        ]
        for name in ("train", "val", "test")
    }
    assert splits == build_splits(rows[::-1])
    assert all(splits.values())
    assert len({row["sha256"] for part in splits.values() for row in part}) == 1500
    assert sum(len({r["source_id"] for r in part}) for part in splits.values()) == 100
    counts = Counter(row["category"] for part in splits.values() for row in part)
    assert counts == {
        "persona_dialogue": 675,
        "letters": 375,
        "diaries": 225,
        "literary_qa": 75,
        "character_llm_protective": 150,
    }


@pytest.mark.parametrize("field", ["category", "source_id"])
def test_missing_field(field: str) -> None:
    rows = corpus()
    del rows[0][field]
    with pytest.raises(ValueError, match=field):
        build_splits(rows)


def test_protective_floor() -> None:
    with pytest.raises(ValueError, match="150 protective"):
        build_splits(corpus()[:-1])


def test_inexact_mix() -> None:
    with pytest.raises(ValueError, match="mix"):
        build_splits(corpus()[1:])


def test_role_order() -> None:
    rows = corpus()
    rows[0]["messages"].reverse()
    with pytest.raises(ValueError, match="role order"):
        build_splits(rows)


def test_duplicate_across_sources() -> None:
    rows = corpus()
    rows[0]["messages"] = rows[1]["messages"]
    with pytest.raises(ValueError, match="duplicate"):
        build_splits(rows)


def test_source_overlap() -> None:
    splits = build_splits(corpus())
    splits["val"][0]["source_id"] = splits["train"][0]["source_id"]
    with pytest.raises(ValueError, match="overlap"):
        validate_splits(splits)


def test_tampering() -> None:
    splits = build_splits(corpus())
    splits["test"][0]["messages"][0]["content"] = "changed"
    with pytest.raises(ValueError, match="hash mismatch"):
        validate_splits(splits)


def test_insufficient_sources() -> None:
    with pytest.raises(ValueError, match="nonempty"):
        build_splits([dict(row, source_id="one") for row in corpus()])

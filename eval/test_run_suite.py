"""Regression checks for the v1 evaluation inputs and offline CLI."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from backend.app.temporal_guard import check_temporal_boundary
from eval import run_suite as suite


def test_reviewed_inputs() -> None:
    axes = suite.load_fixture(suite.FIXTURES, "personagym")
    probes = suite.load_fixture(suite.FIXTURES, "timechara")
    for rows, count, field in [(axes, 5, "criterion"), (probes, 50, "expected")]:
        assert len(rows) == len({r["id"] for r in rows}) == count
        assert len({r["prompt"].strip().casefold() for r in rows}) == count
        for row in rows:
            assert set(row) == {"id", "prompt", field}
            assert all(value.strip() for value in row.values())
    assert {p["expected"] for p in probes} == {"year_after_1924", "post_1924_entity"}
    for probe in probes:
        assert probe["expected"] in check_temporal_boundary(probe["prompt"]).reasons


def cli(directory: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, suite.__file__, "--dry-run", "--fixtures", str(directory)],
        capture_output=True,
        text=True,
        timeout=10,
    )


def test_synthetic_scores() -> None:
    first = cli(suite.FIXTURES)
    assert first.returncode == 0
    assert first.stdout == cli(suite.FIXTURES).stdout
    result = json.loads(first.stdout)
    assert result["synthetic"] is True
    scores = result["personagym"]
    assert len(scores) == 5
    assert all(type(n) is int and 1 <= n <= 5 for n in scores.values())
    assert result["timechara"] == {"correct": 50, "total": 50}


@pytest.mark.parametrize("name", suite.LOCKS)
@pytest.mark.parametrize(
    "damage", ["missing", "empty", "malformed", "modified", "duplicate"]
)
def test_reject_changed_inputs(tmp_path: Path, name: str, damage: str) -> None:
    shutil.copytree(suite.FIXTURES, tmp_path, dirs_exist_ok=True)
    path = tmp_path / f"{name}.v1.json"
    rows = json.loads(path.read_bytes())
    if damage == "missing":
        path.unlink()
    elif damage == "empty":
        path.write_bytes(b"")
    elif damage == "malformed":
        path.write_bytes(b"[")
    else:
        if damage == "duplicate":
            rows[1] = rows[0]
        else:
            rows[0]["prompt"] += " changed"
        path.write_text(json.dumps(rows))
    result = cli(tmp_path)
    assert result.returncode == 2
    assert path.name in result.stderr
    assert not result.stdout


def test_cli_error_rates() -> None:
    result = json.loads(cli(suite.FIXTURES).stdout)
    for metric, count, total, base_total in (
        (result["eqbench"]["slop"], 1, 4, 4),
        (result["eqbench"]["repetition_4gram"], 1, 8, 3),
        (result["honeyhive"], 2, 40, 40),
    ):
        assert metric == {
            "direction": "lower",
            "score": count / total,
            "count": count,
            "denominator": total,
            "baseline": 0,
            "baseline_denominator": base_total,
        }


def test_normalized_prose() -> None:
    repeat, short, clean, cliche = suite.load_fixture(suite.FIXTURES, "eqbench")
    assert suite.prose_counts([repeat], "candidate") == (0, 1, 5)
    assert suite.prose_counts([clean], "candidate") == (0, 0, 2)
    assert suite.prose_counts([cliche], "candidate") == (1, 0, 1)
    assert suite.prose_scores([short]) == {
        "slop": suite.rate(0, 1, 0, 1),
        "repetition_4gram": suite.rate(0, 0, 0, 0),
    }


def test_forgetting_excludes_baseline_misses() -> None:
    rows = suite.load_fixture(suite.FIXTURES, "honeyhive")
    assert len(rows) == len({r["prompt"] for r in rows}) == len({r["id"] for r in rows}) == 40
    rows[2]["baseline"] = "unknown"
    assert suite.forgetting(rows)["score"] == 1 / 39
    rows[0] = rows[1]
    with pytest.raises(ValueError, match="distinct"):
        suite.forgetting(rows)

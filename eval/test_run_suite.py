"""Regression checks for the v1 evaluation inputs and offline CLI."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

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
    assert result["retrieval"] == pytest.approx(
        {"recall_at_5": 0.7, "mrr_at_3": 4 / 15}
    )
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
    assert (
        len(rows)
        == len({r["prompt"] for r in rows})
        == len({r["id"] for r in rows})
        == 40
    )
    rows[2]["baseline"] = "unknown"
    assert suite.forgetting(rows)["score"] == 1 / 39
    rows[0] = rows[1]
    with pytest.raises(ValueError, match="distinct"):
        suite.forgetting(rows)


@pytest.mark.parametrize(
    "ranking,recall,mrr",
    [
        ("aab", 1, 1),
        ("xxzab", 1, 1 / 3),
        ("xyza", 0.5, 0),
        ("xyzwab", 0.5, 0),
        ("xyzwva", 0, 0),
        ("aa", 0.5, 1),
        ("", 0, 0),
    ],
)
def test_unique_ranks(ranking: str, recall: float, mrr: float) -> None:
    passages = [SimpleNamespace(metadata={"chunk_key": key}) for key in ranking]
    scores = suite.retrieval_scores({"q": ["a", "b"]}, {"q": passages})
    assert scores == {"recall_at_5": recall, "mrr_at_3": mrr}


@pytest.mark.parametrize("truth", [{}, {"q": []}, {"q": [" "]}, {"": ["a"]}])
def test_undefined_judgments(truth: dict[str, list[str]]) -> None:
    with pytest.raises(ValueError, match="judgments"):
        suite.retrieval_scores(truth, {})


def test_unreturned_query_and_missing_key() -> None:
    truth = {"q": ["a"]}
    assert suite.retrieval_scores(truth, {}) == {"recall_at_5": 0, "mrr_at_3": 0}
    with pytest.raises(ValueError, match="chunk_key"):
        suite.retrieval_scores(truth, {"q": [SimpleNamespace(metadata={})]})


def test_offline_scorecards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Compare the CLI artifacts with network access forbidden."""
    import socket

    def offline(*args: object, **kwargs: object) -> None:
        pytest.fail("Network access during dry run")

    monkeypatch.setattr(socket, "socket", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    output = tmp_path / "reports"
    monkeypatch.setattr(
        sys, "argv", ["suite", "--dry-run", "--output-dir", str(output)]
    )
    suite.main()
    result = json.loads((output / "scorecard.json").read_text())
    report = (output / "scorecard.md").read_text()
    assert result["synthetic"] is True
    assert "Simulated result" in report
    for key in ("candidate", "benchmark_version", "missing_evidence"):
        assert result[key] and result[key] in report
    assert result["counts"] == {
        "personagym": 5,
        "timechara": 50,
        "eqbench": 4,
        "honeyhive": 40,
        "retrieval": 5,
    }
    expected = []
    for gate, count in result["counts"].items():
        assert result[gate]
        for metric, value in result[gate].items():
            fields = value if isinstance(value, dict) else {"": value}
            for field, score in fields.items():
                label = f"{metric}.{field}" if field else metric
                expected.append([gate, str(count), label, str(score)])
    rows = [
        line.strip("| ").split(" | ")
        for line in report.splitlines()
        if line.startswith("| ")
    ]
    assert sorted(rows[2:]) == sorted(expected)

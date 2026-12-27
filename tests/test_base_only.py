"""Exercise the v2 base-to-scorecard handoff without loading a model."""

import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from eval import generate_candidates as gen
from eval import run_suite as suite


@pytest.mark.parametrize("source", ["--adapter-path", "--checkpoint-root"])
def test_exclusive_base_only(source: str) -> None:
    """Reject either adapter selector even in dry-run mode."""
    with pytest.raises(SystemExit) as error:
        gen.main(
            ["--suite-version", "v2", "--base-only", source, "adapter", "--dry-run"]
        )
    assert error.value.code == 2


def test_base_only_v2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Feed all locked base replies into the v2 scorer as its reference."""
    prompts = gen.locked_prompts(suite_version="v2")
    answers = {
        r["id"]: r["expected"]
        for r in suite.load_fixture(suite.FIXTURES, "honeyhive", "v2")
    }
    rows = [
        gen.Candidate(id=p["id"], response=answers.get(p["id"], "A letter."))
        for p in prompts
    ]
    generate = Mock(return_value=[rows])
    monkeypatch.setattr(gen, "generate_batches", generate)
    base = tmp_path / "base_v2.jsonl"
    gen.main(
        [
            "--suite-version",
            "v2",
            "--base-only",
            "--base-model",
            "base",
            "--output-jsonl",
            str(base),
        ]
    )
    generate.assert_called_once_with("base", None, prompts, gen.BATCH_SIZE, False)
    candidate = tmp_path / "adapter.jsonl"
    rows[-1]["response"] = "unknown"
    gen.write_jsonl(candidate, rows)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "run_suite",
            "--suite-version",
            "v2",
            "--candidate-jsonl",
            str(candidate),
            "--base-jsonl",
            str(base),
            "--output-dir",
            str(tmp_path),
        ],
    )
    suite.main()
    result = json.loads((tmp_path / "scorecard.json").read_text())["honeyhive"]
    assert result["baseline_source"] == "base-jsonl"
    assert result["denominator"] == len(answers)
    assert result["count"] == 1

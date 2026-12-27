"""CPU checks for locked candidate prompts and JSONL compatibility."""

import json
from pathlib import Path

from eval import candidate, generate_candidates, run_suite


def test_dry_run_writes_suite_candidate_schema(tmp_path: Path) -> None:
    output = tmp_path / "candidates.jsonl"
    generate_candidates.main(["--dry-run", "--output-jsonl", str(output)])
    prompts = generate_candidates.locked_prompts()
    expected = {row["id"]: row["prompt"] for row in prompts}
    replies = candidate.read_replies(output, expected)
    assert len(prompts) == 99
    assert set(replies) == set(expected)
    assert all(reply.startswith("Dry run response for ") for reply in replies.values())
    assert all(
        set(json.loads(line)) == {"id", "response"}
        for line in output.read_text().splitlines()
    )


def test_run_suite_accepts_generated_personagym_rows(
    tmp_path: Path, monkeypatch
) -> None:
    output = tmp_path / "candidates.jsonl"
    generate_candidates.main(["--dry-run", "--output-jsonl", str(output)])
    monkeypatch.setattr(
        "sys.argv",
        [
            "run_suite",
            "--candidate-jsonl",
            str(output),
            "--output-dir",
            str(tmp_path / "scorecard"),
        ],
    )
    run_suite.main()
    scorecard = json.loads((tmp_path / "scorecard/scorecard.json").read_text())
    assert scorecard["counts"]["timechara"] == 50
    assert scorecard["counts"]["honeyhive"] == 40


def test_prompt_batches_keep_order() -> None:
    prompts = [generate_candidates.Prompt(id=str(i), prompt=str(i)) for i in range(9)]
    assert [
        [row["id"] for row in batch]
        for batch in generate_candidates.prompt_batches(prompts)
    ] == [
        ["0", "1", "2", "3"],
        ["4", "5", "6", "7"],
        ["8"],
    ]

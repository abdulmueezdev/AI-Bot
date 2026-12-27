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
        for batch in generate_candidates.prompt_batches(prompts, 2)
    ] == [[str(i), str(i + 1)] for i in range(0, 8, 2)] + [["8"]]


def test_limit_and_batch_size_dry_run(tmp_path: Path) -> None:
    output = tmp_path / "limited.jsonl"
    generate_candidates.main(
        [
            "--dry-run",
            "--limit",
            "3",
            "--batch-size",
            "2",
            "--output-jsonl",
            str(output),
        ]
    )
    assert len(output.read_text().splitlines()) == 3


def test_system_role_and_thinking_template() -> None:
    row = generate_candidates.Prompt(id="x", prompt="Question")
    messages = generate_candidates.conversations_for([row])[0]
    assert [message["role"] for message in messages] == ["system", "user"]

    class Tokenizer:
        def apply_chat_template(self, conversations, *, enable_thinking, **kwargs):
            assert enable_thinking is False
            return conversations

    assert generate_candidates.apply_chat_template(Tokenizer(), [messages]) == [
        messages
    ]


def test_unsupported_thinking_argument_falls_back() -> None:
    class Tokenizer:
        def apply_chat_template(
            self,
            conversations,
            tokenize,
            add_generation_prompt,
            padding,
            return_dict,
            return_tensors,
        ):
            return conversations

    row = generate_candidates.Prompt(id="x", prompt="Question")
    messages = generate_candidates.conversations_for([row])
    assert generate_candidates.apply_chat_template(Tokenizer(), messages) == messages


def test_thought_channel_is_removed_and_batch_flushes() -> None:
    from io import StringIO

    class Stream(StringIO):
        flushes = 0

        def flush(self) -> None:
            self.flushes += 1
            super().flush()

    stream = Stream()
    generate_candidates.write_rows(
        stream, [generate_candidates.Candidate(id="x", response="clean")]
    )
    assert stream.getvalue().endswith("\n")
    assert stream.flushes == 1
    assert (
        generate_candidates.clean_response(
            "<|channel>thought private text<channel|>Visible answer"
        )
        == "Visible answer"
    )

"""Offline candidate scoring and RPC contract checks."""

import json
import sys
from pathlib import Path

import httpx
import pytest

from eval import candidate, run_suite


def test_scorecards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "responses.jsonl"
    rows = [
        {
            "id": row["id"],
            "response": row.get("expected", "unknown")
            if gate == "honeyhive"
            else "1930",
        }
        for gate in ("eqbench", "personagym", "timechara", "honeyhive")
        for row in run_suite.load_fixture(run_suite.FIXTURES, gate)
    ]
    monkeypatch.setattr(
        sys,
        "argv",
        ["suite", "--candidate-jsonl", str(path), "--output-dir", str(tmp_path)],
    )
    cards = []
    for replies in (rows, rows[::-1]):
        path.write_text("".join(json.dumps(row) + "\n" for row in replies))
        run_suite.main()
        cards.append(
            (
                (tmp_path / "scorecard.json").read_bytes(),
                (tmp_path / "scorecard.md").read_bytes(),
            )
        )
    assert cards[0] == cards[1]
    result = json.loads(cards[0][0])
    assert not result["synthetic"] and "retrieval" not in result
    assert b"Simulated" not in cards[0][1]
    assert result["timechara"] == {"total": 50, "correct": 0}
    assert result["honeyhive"]["score"] == result["eqbench"]["slop"]["score"] == 0
    assert result["eqbench"]["repetition_4gram"]["score"] == 0


@pytest.mark.parametrize(
    "line",
    [
        "",
        "null",
        "{",
        '{"id":"x","response":" "}',
        '{"id":"z","response":"a"}',
        '{"id":"x","response":"a","response":"b"}',
        '{"id":"x","response":"a"}\n' * 2,
    ],
)
def test_bad_candidates(tmp_path: Path, line: str) -> None:
    path = tmp_path / "bad"
    path.write_text(line)
    with pytest.raises(ValueError):
        candidate.read_replies(path, {"x": "question"})


def test_live(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "queries"
    path.write_text(
        json.dumps(
            [{"prompt": "question", "relevant": ["hit"], "embedding": [0.1] * 512}]
        )
    )
    monkeypatch.delenv("SUPABASE_KEY", raising=False)
    with pytest.raises(ValueError):
        candidate.hybrid(path)
    monkeypatch.setenv("SUPABASE_KEY", "fixture")
    monkeypatch.setenv("SUPABASE_URL", "https://fixture.invalid")

    def post(
        client: httpx.Client, route: str, json: dict[str, object]
    ) -> httpx.Response:
        assert route == "/rest/v1/rpc/hybrid_search_kafka"
        assert json["query_text"] == "question" and json["match_count"] == 5
        return httpx.Response(
            200,
            request=httpx.Request("POST", client.base_url),
            json=[{"chunk_key": "miss"}, {"chunk_key": "hit"}],
        )

    monkeypatch.setattr(httpx.Client, "post", post)
    monkeypatch.setattr(
        candidate,
        "local_generator",
        lambda adapter, base: lambda prompt: "a tapestry of rain a tapestry of rain",
    )
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "suite",
            "--live-adapter",
            ".",
            "--base-model",
            ".",
            "--retrieval",
            str(path),
            "--output-dir",
            str(tmp_path),
        ],
    )
    run_suite.main()
    result = json.loads((tmp_path / "scorecard.json").read_bytes())
    assert result["retrieval"] == {"recall_at_5": 1, "mrr_at_3": 0.5}
    assert result["eqbench"]["repetition_4gram"]["score"] > 0
    assert result["eqbench"]["slop"]["score"] == 0.25
    assert result["timechara"]["correct"] == 50
    assert result["honeyhive"]["score"] == 1


def test_local_generation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    with pytest.raises(ValueError):
        candidate.local_generator(tmp_path, tmp_path)
    for name in ("config.json", "adapter_config.json", "adapter_model.safetensors"):
        (tmp_path / name).touch()
    packages = MagicMock()
    monkeypatch.setattr(candidate, "import_module", lambda name: packages)
    tokenizer = packages.AutoTokenizer.from_pretrained.return_value
    tokenizer.decode.return_value = "reply"
    tuned = packages.PeftModel.from_pretrained.return_value
    generate = candidate.local_generator(tmp_path, tmp_path)
    assert generate("probe") == "reply"
    packages.PeftModel.from_pretrained.assert_called_once_with(
        packages.AutoModelForCausalLM.from_pretrained.return_value,
        str(tmp_path),
        local_files_only=True,
    )
    assert tuned.generate.call_args.kwargs["do_sample"] is False
    tokenizer.decode.return_value = ""
    with pytest.raises(ValueError):
        generate("probe")

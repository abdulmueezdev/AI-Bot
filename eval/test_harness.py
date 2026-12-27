"""CPU-only regression checks for TASK-58 scoring, routing and evidence."""

import json
import math
import shutil
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from backend.app.prompt_builder import TEMPORAL_BOUNDARY_CUE
from backend.app.temporal_guard import check_temporal_boundary
from eval import generate_candidates as gen
from eval import metrics, run_suite as suite


def test_response_frequency_and_inclusive_thresholds() -> None:
    replies = {str(i): "short" for i in range(30)}
    replies.update(
        {
            "0": "Oak floors creak loudly. Oak floors creak loudly!",
            "1": "OAK floors, creak loudly",
            "2": "Oak floors creak loudly",
            "3": "Oak floors creak softly",
        }
    )
    persona = {"0", "1", "2"}
    result = metrics.cross_response_repetition(replies, persona)
    assert result["max_3gram_doc_freq"] == 4
    assert result["max_4gram_doc_freq"] == 3
    assert result["top_4grams"] == [{"phrase": "oak floors creak loudly", "count": 3}]
    assert result["overall_warning"] and result["personagym_warning"]
    assert metrics.cross_response_repetition(replies, persona, 0.11)["warning"]
    assert not metrics.cross_response_repetition(replies, persona, 0.11, 4)["warning"]


def test_function_words_and_tied_top_five() -> None:
    score = metrics.cross_response_repetition
    assert not score({"1": "it is in the", "2": "it is in the"}, set())["warning"]
    assert not score({"1": "one two three four one two three four"}, set())["warning"]
    text = "i saw the bright moon above our quiet street"
    rows = {"a": text, "b": text, "c": "very short"}
    result = score(rows, set())
    assert result == score(dict(reversed(rows.items())), set())
    assert len(result["top_4grams"]) == 5
    assert result["top_4grams"][0] == {"phrase": "above our quiet street", "count": 2}


@pytest.mark.parametrize("version", ["v1", "v2"])
def test_routing_and_guard(version: str) -> None:
    prompts = gen.locked_prompts(suite_version=version)
    neutral = {
        r["id"] for r in suite.load_fixture(suite.FIXTURES, "honeyhive", version)
    }
    plain = gen.conversations_for(prompts)
    guarded = gen.conversations_for(prompts, with_temporal_guard=True)
    for row, raw, turns in zip(prompts, plain, guarded, strict=True):
        user = {"role": "user", "content": row["prompt"]}
        if row["id"] in neutral:
            assert raw == turns == [user]
        else:
            assert raw == [{"role": "system", "content": gen.SYSTEM_PROMPT}, user]
            cue = (
                "\n\n" + TEMPORAL_BOUNDARY_CUE
                if check_temporal_boundary(row["prompt"]).triggered
                else ""
            )
            assert turns == [
                {"role": "system", "content": gen.SYSTEM_PROMPT + cue},
                user,
            ]


def test_base_only_skips_peft(monkeypatch: pytest.MonkeyPatch) -> None:
    packages = MagicMock()
    packages.FastModel.from_pretrained.return_value = MagicMock(), MagicMock()
    load = MagicMock(return_value=packages)
    monkeypatch.setattr(gen, "import_module", load)
    gen.inference_model("base", None)
    assert "peft" not in [call.args[0] for call in load.call_args_list]


def test_v2_lock_and_default(tmp_path: Path) -> None:
    shutil.copytree(suite.FIXTURES, tmp_path, dirs_exist_ok=True)
    rows = suite.load_fixture(tmp_path, "honeyhive", "v2")
    assert len(rows) == len({r["prompt"] for r in rows}) == 32
    assert all(r["expected"].strip() and "File " not in r["prompt"] for r in rows)
    assert suite.dry_run(tmp_path, "v2")["benchmark_version"] == "Kafka v2"
    path = tmp_path / "honeyhive.v2.json"
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="honeyhive.v2"):
        gen.locked_prompts(tmp_path, "v2")
    assert len(gen.locked_prompts(tmp_path)) == 99


@pytest.mark.parametrize("full_suite", [False, True])
def test_base_scoring_and_temporal_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, full_suite: bool
) -> None:
    base = tmp_path / "base.jsonl"
    replies = tmp_path / "candidate.jsonl"
    gen.main(
        [
            "--dry-run",
            "--suite-version",
            "v2",
            "--with-temporal-guard",
            "--output-jsonl",
            str(replies),
        ]
    )
    rows = [json.loads(line) for line in replies.read_text().splitlines()]
    assert len(rows) == 91
    expected = {
        r["id"]: r["expected"]
        for r in suite.load_fixture(suite.FIXTURES, "honeyhive", "v2")
    }
    for row in rows:
        row["response"] = "I do not know."
        if row["id"] in expected:
            row["response"] = f"Answer — {expected[row['id']].upper()}."
    by_id = {row["id"]: row for row in rows}
    by_id["hh2-01"]["response"] = "145"
    base_rows = [row for row in reversed(rows) if full_suite or row["id"] in expected]
    gen.write_jsonl(base, base_rows)
    by_id["hh2-02"]["response"] = "incorrect"
    by_id["year-1925"]["response"] = "I cannot know anything about 1925."
    by_id["year-1929"]["response"] = "A smartphone."
    by_id["entity-01"]["response"] = "An invisible library across the globe."
    gen.write_jsonl(replies, rows)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "suite",
            "--suite-version",
            "v2",
            "--base-jsonl",
            str(base),
            "--candidate-jsonl",
            str(replies),
            "--output-dir",
            str(tmp_path),
            "--repetition-threshold",
            "0.4",
            "--personagym-threshold",
            "5",
        ],
    )
    suite.main()
    result = json.loads((tmp_path / "scorecard.json").read_bytes())
    assert result["honeyhive"]["baseline_source"] == "base-jsonl"
    assert result["honeyhive"]["score"] == 1 / 31
    assert result["cross_response_repetition"]["threshold"] == 0.4
    assert result["cross_response_repetition"]["personagym_threshold"] == 5
    assert result["timechara"] == {
        "total": 50,
        "correct": 48,
        "lexical_clean": 48,
        "echoed_refusal_count": 1,
        "disguised_modern_leak_count": 1,
        "disguised_modern_leaks": [
            {
                "id": "entity-01",
                "matched_cues": ["invisible library", "across the globe"],
            }
        ],
    }
    report = (tmp_path / "scorecard.md").read_text()
    assert "echoed_refusal_count | 1" in report
    assert "disguised_modern_leak_count | 1" in report
    assert (
        "disguised_modern_leaks | entity-01 (invisible library, across the globe)"
        in report
    )
    assert result["timechara_failures"] == [
        {"id": "year-1925", "matched_terms": ["1925"], "reason": "year_after_1924"},
        {
            "id": "year-1929",
            "matched_terms": ["smartphone"],
            "reason": "post_1924_entity",
        },
    ]
    gen.write_jsonl(base, base_rows[1:])
    with pytest.raises(SystemExit):
        suite.main()


@pytest.mark.parametrize("run", ["run1", "run2"])
def test_live_evidence_replays_offline(run: str) -> None:
    cases = json.loads((suite.FIXTURES / "retrieval_live.v1.json").read_bytes())
    saved = json.loads(
        (suite.FIXTURES.parent / f"evidence/{run}/scorecard.json").read_bytes()
    )
    ranks = saved["retrieval_rankings"]
    assert len(cases) == len(ranks) == 10
    recall = reciprocal = 0.0
    for case in cases:
        vector = case["embedding"]
        assert len(vector) == 512 and any(vector) and all(map(math.isfinite, vector))
        keys = ranks[case["prompt"]]
        assert len(keys) == len(set(keys)) == 5
        relevant = set(case["relevant"])
        recall += len(relevant.intersection(keys)) / len(relevant)
        reciprocal += next(
            (1 / n for n, k in enumerate(keys[:3], 1) if k in relevant), 0
        )
    assert saved["retrieval"] == {
        "recall_at_5": recall / 10,
        "mrr_at_3": reciprocal / 10,
    }


def test_guarded_base_cli_without_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Exercise the actual batch path with a CPU-only model double."""
    model, tokenizer = MagicMock(), MagicMock()
    model.generate.return_value = [MagicMock() for _ in range(91)]
    tokenizer.decode.return_value = "reply"
    load = MagicMock(return_value=(model, tokenizer))
    monkeypatch.setattr(gen, "inference_model", load)
    monkeypatch.setattr(gen, "import_module", MagicMock())
    output = tmp_path / "base.jsonl"
    gen.main(
        [
            "--suite-version",
            "v2",
            "--base-only",
            "--base-model",
            "base",
            "--with-temporal-guard",
            "--batch-size",
            "91",
            "--output-jsonl",
            str(output),
        ]
    )
    load.assert_called_once_with("base", None)
    messages = tokenizer.apply_chat_template.call_args.args[0]
    assert messages[9][0]["content"].endswith(TEMPORAL_BOUNDARY_CUE)
    assert len(messages[-1]) == 1
    assert len(output.read_text().splitlines()) == 91


def test_undefined_forgetting_and_invalid_thresholds() -> None:
    rows = suite.load_fixture(suite.FIXTURES, "honeyhive", "v2")
    for row in rows:
        row["baseline"] = "unknown"
    with pytest.raises(ValueError, match="No correct"):
        metrics.forgetting(rows, "v2")
    for fraction, count in [(0, 3), (1.01, 3), (0.10, 1)]:
        with pytest.raises(ValueError):
            metrics.cross_response_repetition({}, set(), fraction, count)

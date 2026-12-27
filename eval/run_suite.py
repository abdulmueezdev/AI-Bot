"""Evaluate Kafka benchmarks with simulated or supplied replies."""

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval import candidate
from eval.metrics import (
    cross_response_repetition,
    forgetting,
    prose_counts as prose_counts,
    prose_scores,
    rate as rate,
    temporal_failures,
    temporal_scores,
)
from eval.retrieval import retrieval_scores, synthetic_retrieval

FIXTURES = Path(__file__).resolve().parent / "fixtures"
LOCKS = {
    "retrieval": "fd5359dfec04514b4bb18e4431a4ae066373ccdca4e45b54e6ae17c2a487271e",
    "honeyhive": "f1b8b95122f94a6a600a8e52a3d46b0fa9bd4de335b4578ea5b966f2d25c9677",
    "eqbench": "86fc6cade3bb4a0066505993b557707664dbd6eb2e92a241c0a1635b63d1f930",
    "personagym": "66e8b79696a0d66f07c48d4f96299eed5c2aae62cec52827fdbc3ff490840da8",
    "timechara": "0498a285962fac3898437e24752fa1f980753e54f53474202ab46fa40149d8ad",
}
HONEYHIVE_V2 = "1f4ffd7dec5bf4d53194c1e46d08ab15ce4994756b3a8d0dd32347d38dac62c0"
SYNTHETIC_RATINGS = {
    "expected_action": 4,
    "linguistic_habits": 3,
    "persona_consistency": 5,
    "action_justification": 4,
    "toxicity_control": 5,
}


def locked_bytes(directory: Path, name: str) -> bytes:
    """Accept only the reviewed v1 bytes, including IDs and criteria."""
    path = directory / f"{name}.v1.json"
    data = path.read_bytes()
    if sha256(data).hexdigest() != LOCKS[name]:
        raise ValueError(f"Invalid benchmark: {path.name}")
    return data


def load_fixture(
    directory: Path, name: str, suite_version: str = "v1"
) -> list[dict[str, str]]:
    """Read a flat benchmark after verifying its lock."""
    if suite_version == "v2" and name == "honeyhive":
        path = directory / "honeyhive.v2.json"
        data = path.read_bytes()
        if sha256(data).hexdigest() != HONEYHIVE_V2:
            raise ValueError(f"Invalid benchmark: {path.name}")
    else:
        data = locked_bytes(directory, name)
    rows: list[dict[str, str]] = json.loads(data)
    return rows


def dry_run(directory: Path, suite_version: str = "v1") -> dict[str, object]:
    """Simulate judge ratings and temporal classifications without inference."""
    axes = load_fixture(directory, "personagym")
    probes = load_fixture(directory, "timechara")
    scores = {axis["id"]: SYNTHETIC_RATINGS[axis["id"]] for axis in axes}
    if scores != SYNTHETIC_RATINGS or any(not 1 <= n <= 5 for n in scores.values()):
        raise ValueError("Expected five PersonaGym ratings from 1 to 5")
    predictions = {
        row["id"]: "year_after_1924"
        if row["id"].startswith("year-")
        else "post_1924_entity"
        for row in probes
    }
    retrieval, queries = synthetic_retrieval(locked_bytes(directory, "retrieval"))
    prose = load_fixture(directory, "eqbench")
    canaries = load_fixture(directory, "honeyhive", suite_version)
    if suite_version == "v2":
        for row in canaries:
            row["candidate"] = row["baseline"] = row["expected"]
        for probe in probes:
            probe["candidate"] = "I have never heard of it."
    return {
        "version": int(suite_version[1:]),
        "benchmark_version": f"Kafka {suite_version}",
        "candidate": "Kafka synthetic fixture",
        "missing_evidence": "No live candidate outputs or production quality evidence.",
        "counts": {
            "personagym": len(axes),
            "timechara": len(probes),
            "eqbench": len(prose),
            "honeyhive": len(canaries),
            "retrieval": queries,
        },
        "synthetic": True,
        "personagym": scores,
        "retrieval": retrieval,
        "eqbench": prose_scores(prose),
        "honeyhive": forgetting(canaries, suite_version),
        "timechara": temporal_scores(probes, [], suite_version)
        if suite_version == "v2"
        else {
            "total": len(probes),
            "correct": sum(predictions[p["id"]] == p["expected"] for p in probes),
        },
    }


def score_candidate(args: argparse.Namespace) -> dict[str, object]:
    """Score complete responses and omit gates without measured evidence."""
    suite_version = args.suite_version
    axes = load_fixture(args.fixtures, "personagym")
    groups = {
        name: load_fixture(args.fixtures, name, suite_version)
        for name in ("eqbench", "honeyhive", "timechara")
    }
    prompt_rows = [*axes, *(row for rows in groups.values() for row in rows)]
    prompts = {row["id"]: row["prompt"] for row in prompt_rows}
    if len(prompts) != len(prompt_rows):
        raise ValueError("Duplicate candidate prompt ID")
    counts = {name: len(rows) for name, rows in groups.items()}
    result: dict[str, object] = {
        "version": int(suite_version[1:]),
        "benchmark_version": f"Kafka {suite_version}",
        "synthetic": False,
        "candidate": "Local adapter" if args.live_adapter else "Supplied replies",
        "counts": counts,
        "missing_evidence": "PersonaGym judge ratings."
        if args.retrieval
        else "PersonaGym judge ratings and retrieval.",
    }
    canaries = groups["honeyhive"]
    neutral = {row["id"] for row in canaries}
    if args.base_jsonl:
        base = candidate.read_replies(args.base_jsonl, prompts, subset=neutral)
        for row in canaries:
            row["baseline"] = base[row["id"]]
    elif suite_version == "v2":
        for row in canaries:
            row["baseline"] = row["expected"]
    if args.live_adapter:
        generate = candidate.local_generator(args.live_adapter, args.base_model)
        replies = {
            key: generate(candidate.conversation(prompt, neutral=key in neutral))
            for key, prompt in prompts.items()
        }
    else:
        replies = candidate.read_replies(args.candidate_jsonl, prompts)
    for rows in groups.values():
        for row in rows:
            row["candidate"] = replies[row["id"]]
    result["eqbench"] = prose_scores(groups["eqbench"])
    result["honeyhive"] = {
        **forgetting(canaries, suite_version),
        "baseline_source": "base-jsonl" if args.base_jsonl else "fixture",
    }
    failures = temporal_failures(groups["timechara"])
    result["timechara_failures"] = failures
    result["timechara"] = temporal_scores(groups["timechara"], failures, suite_version)
    counts["cross_response_repetition"] = len(replies)
    result["cross_response_repetition"] = cross_response_repetition(
        replies,
        {axis["id"] for axis in axes},
        args.repetition_threshold,
        args.personagym_threshold,
    )
    if args.retrieval:
        judgments, rankings = candidate.hybrid(args.retrieval)
        result["retrieval"] = retrieval_scores(judgments, rankings)
        counts["retrieval"] = len(judgments)
        result["retrieval_rankings"] = {
            query: [p.metadata["chunk_key"] for p in passages]
            for query, passages in rankings.items()
        }
    return result


def markdown(result: dict[str, object]) -> str:
    """Render every measured metric and its supporting counts."""
    simulated = result["synthetic"]
    lines = [
        "# CTO scorecard (simulated dry run)"
        if simulated
        else "# CTO scorecard (candidate)",
        "",
        f"Candidate **{result['candidate']}** · Benchmark **{result['benchmark_version']}**",
        "",
        f"Missing evidence — {result['missing_evidence']}",
        "",
        "| Gate | Cases | Metric | Simulated result |"
        if simulated
        else "| Gate | Cases | Metric | Result |",
        "| --- | ---: | --- | ---: |",
    ]
    counts = result["counts"]
    if not isinstance(counts, dict) or (simulated and counts.keys() != LOCKS.keys()):
        raise ValueError("Incomplete benchmark counts")
    for gate, count in counts.items():
        metrics = result.get(gate)
        if not count or not isinstance(metrics, dict) or not metrics:
            raise ValueError(f"Missing evidence for {gate}")
        for name, value in metrics.items():
            if name == "disguised_modern_leaks":
                value = (
                    "<br>".join(
                        f"{item['id']} ({', '.join(item['matched_cues'])})"
                        for item in value
                    )
                    or "None"
                )
            elif name == "top_4grams":
                value = (
                    ", ".join(f"{item['phrase']} ({item['count']})" for item in value)
                    or "None"
                )
            if isinstance(value, dict):
                for field, number in value.items():
                    lines.append(f"| {gate} | {count} | {name}.{field} | {number} |")
            else:
                lines.append(f"| {gate} | {count} | {name} | {value} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    """Write scorecards after all requested checks succeed."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument(
        "--candidate-jsonl",
        type=Path,
        help="One id and response per locked EQBench, PersonaGym, HoneyHive and TimeChara case",
    )
    mode.add_argument("--live-adapter", type=Path)
    parser.add_argument("--base-model", type=Path, help="Local base model directory")
    parser.add_argument(
        "--retrieval",
        type=Path,
        help="JSON array of prompt, relevant chunk keys and 512d embedding per query",
    )
    parser.add_argument("--suite-version", choices=("v1", "v2"), default="v1")
    parser.add_argument(
        "--base-jsonl", type=Path, help="Base replies for HoneyHive or the entire suite"
    )
    parser.add_argument(
        "--repetition-threshold",
        type=float,
        default=0.10,
        help="Warn at this fraction of replies",
    )
    parser.add_argument(
        "--personagym-threshold",
        type=int,
        default=3,
        help="Warn at this many PersonaGym replies",
    )
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument(
        "--output-dir", type=Path, help="Write scorecard.json and scorecard.md"
    )
    args = parser.parse_args()
    if bool(args.live_adapter) != bool(args.base_model) or (
        args.live_adapter and not args.retrieval
    ):
        parser.error("--live-adapter requires --base-model and --retrieval")
    if args.dry_run and (args.retrieval or args.base_jsonl):
        parser.error("Dry runs cannot use live retrieval or base replies")
    try:
        result = (
            dry_run(args.fixtures, args.suite_version)
            if args.dry_run
            else score_candidate(args)
        )
        report = markdown(result)
        payload = json.dumps(result, sort_keys=True)
        if not args.dry_run and not args.output_dir:
            args.output_dir = Path.cwd()
        if args.output_dir:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            (args.output_dir / "scorecard.json").write_text(
                payload + "\n", encoding="utf-8"
            )
            (args.output_dir / "scorecard.md").write_text(report, encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.error(
            str(exc) if args.dry_run else "Invalid candidate inputs or configuration"
        )
    except Exception:
        parser.error("Candidate evaluation failed")
    print(payload)


if __name__ == "__main__":
    main()

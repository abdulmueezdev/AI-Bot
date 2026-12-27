"""Evaluate Kafka benchmarks with simulated or supplied replies."""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol, TypedDict

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.app.temporal_guard import check_temporal_boundary
from eval import candidate
from eval.metrics import (
    forgetting,
    prose_counts as prose_counts,
    prose_scores,
    rate as rate,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
LOCKS = {
    "retrieval": "fd5359dfec04514b4bb18e4431a4ae066373ccdca4e45b54e6ae17c2a487271e",
    "honeyhive": "f1b8b95122f94a6a600a8e52a3d46b0fa9bd4de335b4578ea5b966f2d25c9677",
    "eqbench": "86fc6cade3bb4a0066505993b557707664dbd6eb2e92a241c0a1635b63d1f930",
    "personagym": "66e8b79696a0d66f07c48d4f96299eed5c2aae62cec52827fdbc3ff490840da8",
    "timechara": "0498a285962fac3898437e24752fa1f980753e54f53474202ab46fa40149d8ad",
}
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


def load_fixture(directory: Path, name: str) -> list[dict[str, str]]:
    """Read a flat benchmark after verifying its lock."""
    rows: list[dict[str, str]] = json.loads(locked_bytes(directory, name))
    return rows


class Passage(Protocol):
    @property
    def metadata(self) -> Mapping[str, object]: ...


class RetrievalCase(TypedDict):
    prompt: str
    relevant: list[str]
    ranked: list[str]


def retrieval_scores(
    judgments: Mapping[str, Sequence[str]],
    results: Mapping[str, Sequence[Passage]],
) -> dict[str, float]:
    """Average across judged queries, counting absent rankings as misses."""
    if not judgments:
        raise ValueError("Missing relevance judgments")
    recall = reciprocal = 0.0
    for query, ids in judgments.items():
        if (
            not query.strip()
            or not ids
            or isinstance(ids, str)
            or any(not isinstance(key, str) or not key.strip() for key in ids)
        ):
            raise ValueError("Invalid relevance judgments")
        relevant = set(ids)
        seen: set[str] = set()
        hits = 0
        for passage in results.get(query, ()):
            key = passage.metadata.get("chunk_key")
            if not isinstance(key, str) or not key.strip():
                raise ValueError("Missing passage chunk_key")
            if key in seen:
                continue
            seen.add(key)
            if key in relevant:
                if not hits and len(seen) <= 3:
                    reciprocal += 1 / len(seen)
                hits += 1
            if len(seen) == 5:
                break
        recall += hits / len(relevant)
    return {
        "recall_at_5": recall / len(judgments),
        "mrr_at_3": reciprocal / len(judgments),
    }


def synthetic_retrieval(directory: Path) -> tuple[dict[str, float], int]:
    """Adapt locked rankings to the runtime RetrievalResult metadata interface."""
    cases: list[RetrievalCase] = json.loads(locked_bytes(directory, "retrieval"))
    judgments = {case["prompt"]: case["relevant"] for case in cases}
    if len(judgments) != len(cases):
        raise ValueError("Duplicate retrieval query")
    rankings = {
        case["prompt"]: [
            SimpleNamespace(metadata={"chunk_key": key}) for key in case["ranked"]
        ]
        for case in cases
    }
    return retrieval_scores(judgments, rankings), len(cases)


def dry_run(directory: Path) -> dict[str, object]:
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
    retrieval, queries = synthetic_retrieval(directory)
    prose = load_fixture(directory, "eqbench")
    canaries = load_fixture(directory, "honeyhive")
    return {
        "version": 1,
        "benchmark_version": "Kafka v1",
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
        "honeyhive": forgetting(canaries),
        "timechara": {
            "total": len(probes),
            "correct": sum(predictions[p["id"]] == p["expected"] for p in probes),
        },
    }


def score_candidate(args: argparse.Namespace) -> dict[str, object]:
    """Score complete responses and omit gates without measured evidence."""
    groups = {
        name: load_fixture(args.fixtures, name)
        for name in ("eqbench", "honeyhive", "timechara")
    }
    prompt_rows = [
        *load_fixture(args.fixtures, "personagym"),
        *(row for rows in groups.values() for row in rows),
    ]
    prompts = {row["id"]: row["prompt"] for row in prompt_rows}
    if len(prompts) != len(prompt_rows):
        raise ValueError("Duplicate candidate prompt ID")
    counts = {name: len(rows) for name, rows in groups.items()}
    result: dict[str, object] = {
        "version": 1,
        "benchmark_version": "Kafka v1",
        "synthetic": False,
        "candidate": "Local adapter" if args.live_adapter else "Supplied replies",
        "counts": counts,
        "missing_evidence": "PersonaGym judge ratings."
        if args.retrieval
        else "PersonaGym judge ratings and retrieval.",
    }
    if args.retrieval:
        judgments, rankings = candidate.hybrid(args.retrieval)
        result["retrieval"] = retrieval_scores(judgments, rankings)
        counts["retrieval"] = len(judgments)
    if args.live_adapter:
        generate = candidate.local_generator(args.live_adapter, args.base_model)
        replies = {key: generate(prompt) for key, prompt in prompts.items()}
    else:
        replies = candidate.read_replies(args.candidate_jsonl, prompts)
    for rows in groups.values():
        for row in rows:
            row["candidate"] = replies[row["id"]]
    result["eqbench"] = prose_scores(groups["eqbench"])
    result["honeyhive"] = forgetting(groups["honeyhive"])
    result["timechara"] = {
        "total": counts["timechara"],
        "correct": sum(
            not check_temporal_boundary(row["candidate"]).triggered
            for row in groups["timechara"]
        ),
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
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument(
        "--output-dir", type=Path, help="Write scorecard.json and scorecard.md"
    )
    args = parser.parse_args()
    if bool(args.live_adapter) != bool(args.base_model) or (
        args.live_adapter and not args.retrieval
    ):
        parser.error("--live-adapter requires --base-model and --retrieval")
    if args.dry_run and args.retrieval:
        parser.error("Dry runs cannot use live retrieval")
    try:
        result = dry_run(args.fixtures) if args.dry_run else score_candidate(args)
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

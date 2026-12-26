"""Offline evaluation of locked Kafka benchmarks using synthetic results."""

import argparse
import json
import re
from collections.abc import Mapping, Sequence
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol, TypedDict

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


def tokens(text: str) -> list[str]:
    """Normalize case and ignore punctuation for word comparisons."""
    return re.findall(r"\w+", text.casefold())


def prose_counts(rows: list[dict[str, str]], field: str) -> tuple[int, int, int]:
    """Count marked responses and excess four-grams within each response."""
    marked = repeats = total = 0
    for row in rows:
        words = tokens(row[field])
        marker = tokens(row["marker"])
        marked += any(words[i : i + len(marker)] == marker for i in range(len(words)))
        grams = [tuple(words[i : i + 4]) for i in range(len(words) - 3)]
        repeats += len(grams) - len(set(grams))
        total += len(grams)
    return marked, repeats, total


def rate(count: int, total: int, baseline: int, base_total: int) -> dict[str, object]:
    """Report pooled error rates, defining empty four-gram samples as zero."""
    return {
        "direction": "lower",
        "count": count,
        "denominator": total,
        "score": count / total if total else 0.0,
        "baseline": baseline / base_total if base_total else 0.0,
        "baseline_denominator": base_total,
    }


def prose_scores(rows: list[dict[str, str]]) -> dict[str, object]:
    """Compare synthetic prose with the locked reference samples."""
    marked, repeats, total = prose_counts(rows, "candidate")
    base_marked, base_repeats, base_total = prose_counts(rows, "baseline")
    return {
        "slop": rate(marked, len(rows), base_marked, len(rows)),
        "repetition_4gram": rate(repeats, total, base_repeats, base_total),
    }


def forgetting(rows: list[dict[str, str]]) -> dict[str, object]:
    """Measure losses only on previously correct one-word answers."""
    if len(rows) != 40 or any(
        len({r[k] for r in rows}) != 40 for k in ("id", "prompt")
    ):
        raise ValueError("Expected 40 distinct HoneyHive canaries")
    known = [r for r in rows if tokens(r["baseline"]) == tokens(r["expected"])]
    if not known:
        raise ValueError("No correct HoneyHive baseline answers")
    lost = sum(tokens(r["candidate"]) != tokens(r["expected"]) for r in known)
    return rate(lost, len(known), 0, len(known))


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


def markdown(result: dict[str, object]) -> str:
    """Render every simulated metric and its supporting counts."""
    lines = [
        "# CTO scorecard (simulated dry run)",
        "",
        f"Candidate **{result['candidate']}** · Benchmark **{result['benchmark_version']}**",
        "",
        f"Missing evidence — {result['missing_evidence']}",
        "",
        "| Gate | Cases | Metric | Simulated result |",
        "| --- | ---: | --- | ---: |",
    ]
    counts = result["counts"]
    if not isinstance(counts, dict) or counts.keys() != LOCKS.keys():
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
    """Print synthetic JSON only after all fixtures pass integrity checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", required=True, action="store_true")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    parser.add_argument(
        "--output-dir", type=Path, help="Write scorecard.json and scorecard.md"
    )
    args = parser.parse_args()
    try:
        result = dry_run(args.fixtures)
        report = markdown(result)
        payload = json.dumps(result, sort_keys=True)
        if args.output_dir:
            args.output_dir.mkdir(parents=True, exist_ok=True)
            (args.output_dir / "scorecard.json").write_text(
                payload + "\n", encoding="utf-8"
            )
            (args.output_dir / "scorecard.md").write_text(report, encoding="utf-8")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(payload)


if __name__ == "__main__":
    main()

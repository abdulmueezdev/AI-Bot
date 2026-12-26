"""Offline evaluation of locked Kafka benchmarks using synthetic results."""

import argparse
import json
from hashlib import sha256
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"
LOCKS = {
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


def load_fixture(directory: Path, name: str) -> list[dict[str, str]]:
    """Accept only the reviewed v1 bytes, including IDs and criteria."""
    path = directory / f"{name}.v1.json"
    data = path.read_bytes()
    if sha256(data).hexdigest() != LOCKS[name]:
        raise ValueError(f"Invalid benchmark: {path.name}")
    rows: list[dict[str, str]] = json.loads(data)
    return rows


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
    return {
        "version": 1,
        "synthetic": True,
        "personagym": scores,
        "timechara": {
            "total": len(probes),
            "correct": sum(predictions[p["id"]] == p["expected"] for p in probes),
        },
    }


def main() -> None:
    """Print synthetic JSON only after both fixtures pass integrity checks."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", required=True, action="store_true")
    parser.add_argument("--fixtures", type=Path, default=FIXTURES)
    args = parser.parse_args()
    try:
        result = dry_run(args.fixtures)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

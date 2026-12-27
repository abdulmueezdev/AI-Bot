"""CPU coverage for capped assembly and document-frequency audits."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from training.build_sft_dataset import Row
from training.prepare_sft_corpus import QUOTAS, assemble
from training.test_prepare_sft_corpus import configure, fixtures, read_rows


def write_rows(path: Path, rows: list[Row]) -> None:
    """Write one document per line."""
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def test_capped_selection(tmp_path: Path) -> None:
    """Check global limits, normalized repeats, quota refill and atomic counting."""
    rows = fixtures()
    for row in rows:
        row["messages"][-1]["content"] = "I hesitate."
    first = rows.pop(0)
    first["messages"][-1]["content"] = "Into the quiet hall. Waiting-room!"
    first["messages"] += [
        dict(role="user", content="Again?"),
        dict(role="assistant", content="INTO the quiet hall. Waiting room."),
    ]
    rows[0]["messages"][0]["content"] = "Into the quiet hall, waiting room?"
    # A rejected row must leave its other motifs and four-grams available.
    extra = []
    for i, reply in enumerate(
        ("Into the quiet, hall. Oak.", "Waiting ROOM. A book lies open.")
    ):
        extra.append(
            dict(
                first,
                category="letters",
                source_id=f"extra-{i}",
                messages=[
                    dict(role="user", content="Where?"),
                    dict(role="assistant", content=reply),
                ],
            )
        )
    rows[1]["messages"][-1]["content"] = "A book lies open. Oak."
    write_rows(tmp_path / "first.jsonl", [first])
    write_rows(tmp_path / "rest.jsonl", extra + rows)
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            dict(
                sources=[{"path": "first.jsonl"}, {"path": "rest.jsonl"}],
                fourgram_cap=2,
                motif_cap=1,
            )
        )
    )
    output = tmp_path / "selected"
    run = subprocess.run(
        [
            sys.executable,
            "-m",
            "training.prepare_sft_corpus",
            str(config),
            str(output),
            "--fourgram-cap",
            "1",
        ],
        check=True,
        capture_output=True,
    )
    assert json.loads(run.stdout) == dict(
        accepted=QUOTAS, rejected=dict(fourgram_cap=1, motif_cap=1)
    )
    assert {r["source_id"] for r in read_rows(output / "corpus.jsonl")} == {
        r["source_id"] for r in [first, *rows]
    }


def test_cap_shortfall(tmp_path: Path) -> None:
    """Keep the quota failure atomic if no replacement is available."""
    config = configure(tmp_path, {"path": "rows.jsonl"})
    rows = fixtures()[:3]
    rows[0]["messages"][1]["content"] *= 2
    write_rows(tmp_path / "rows.jsonl", rows)
    with pytest.raises(ValueError, match='"fourgram_cap": 1'):
        assemble(config, tmp_path / "output", fourgram_cap=2)
    assert not (tmp_path / "output").exists()


@pytest.mark.parametrize("value", [0, -1, True, 1.5, "2", None])
def test_invalid_config_cap(tmp_path: Path, value: object) -> None:
    """Validate caps before opening sources."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps(dict(sources=[{"path": "missing"}], motif_cap=value)))
    with pytest.raises(ValueError, match="cap"):
        assemble(config, tmp_path / "out")


def test_audit_cli(tmp_path: Path) -> None:
    """Report row frequencies, review locations and deterministic top lists."""
    rows = []
    for i, reply in enumerate(
        (
            "The oak, the violin! The oak, the violin! Waiting",
            "THE OAK the violin. Floorboards, plaster, courtyard, milk cans, rain pool, "
            "cobblestones, paraffin lamp. Max would likely say I would tell him.",
            "Internet? That word is strange to me. I have no notion what it is.",
            "The Internet is a global network of computers.",
            "I do not know the word, but it connects machines worldwide.",
            "A network of computers that exchange messages.",
            "It is a global network.",
        )
    ):
        rows.append(
            dict(
                category="character_llm_protective" if 2 <= i <= 5 else "letters",
                source_id=f"row-{i}",
                messages=[
                    dict(role="system", content="Waiting room. The oak the violin."),
                    dict(role="user", content="What is the internet? Waiting room."),
                    dict(role="assistant", content=reply),
                ],
            )
        )
    rows[0]["messages"] += [
        dict(role="user", content="And?"),
        dict(role="assistant", content="Room. The oak the violin. Soaked."),
    ]
    path = tmp_path / "corpus.jsonl"
    write_rows(path, rows)
    run = subprocess.run(
        [sys.executable, "-m", "training.prepare_sft_corpus", "--audit", str(path)],
        capture_output=True,
        check=True,
    )
    report = json.loads(run.stdout)
    assert report["rows"] == 7
    for size in (3, 4):
        top = report[f"top_{size}grams"]
        assert len(top) == 15
        assert top == sorted(top, key=lambda p: (-p["count"], p["phrase"]))
        assert {
            "phrase": "the oak the violin" if size == 4 else "the oak the",
            "count": 2,
        } in top
    assert report["motifs"] == {
        "oak": 2,
        "violin": 2,
        "waiting room": 0,
        "floorboards": 1,
        "plaster": 1,
        "courtyard": 1,
        "milk cans": 1,
        "rain pool": 1,
        "cobblestones": 1,
        "paraffin lamp": 1,
        "max would likely": 1,
        "i would tell him": 1,
    }
    assert report["protective_flags"] == [
        {"line": 4, "source_id": "row-3"},
        {"line": 5, "source_id": "row-4"},
        {"line": 6, "source_id": "row-5"},
    ]

"""Run with backend and offline KTO dependencies via python -m pytest scripts/test_two_loop.py."""

import asyncio
from pathlib import Path
from unittest.mock import Mock

import pytest

from eval.run_suite import FIXTURES, dry_run
from training import colab_kto_gemma4_12b as kto
from training import kto_publish, weekly_kto as job
from training.build_sft_dataset import build_splits, validate_splits
from training.test_build_sft_dataset import corpus
from training.test_weekly_kto import TEXTS, feedback, reviewed

ROOT = Path(__file__).resolve().parents[1]


def test_two_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """Carry reviewed evidence and a revised owner vote through offline validation."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts/etl"))
    monkeypatch.syspath_prepend(str(ROOT / "backend"))
    for key in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY", "SUPABASE_KEY"):
        monkeypatch.setenv(key, "fixture")
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("CLONE_DATA_DIR", str(ROOT / "backend/clones"))

    from app.config import get_settings
    from chunks import chunks
    from ingest_pre1924 import section_fixtures, select
    from tests.test_e2e_gsd04 import USER_A, exercise_chat

    sources, _ = select(section_fixtures())
    passage = next(chunks(*sources[0]))
    assert passage.era_year <= 1924
    models = {key for key in type(get_settings()).model_fields if key.endswith("_model")}
    serving = get_settings().model_dump(include=models)
    train = Mock()
    publish = Mock()
    monkeypatch.setattr(kto, "fit", train)
    monkeypatch.setattr(kto_publish, "publish", publish)
    rows = asyncio.run(exercise_chat(passage.content, TEXTS[2]))
    assert len(rows) == 1 and rows[0]["user_id"] == USER_A
    vote = job.sanitize(rows[0], job.analyzer())
    assert vote and vote.rating == "down" and vote.answer == "A quiet letter."
    assert vote.reason and "[REDACTED]" in vote.reason
    assert all(raw not in vote.reason for raw in ("Alice", "Johnson", "alice@", "2671"))

    votes = feedback(50, 29)
    monkeypatch.setattr(job, "export_feedback", lambda: votes)
    manifest = reviewed(monkeypatch, 35)
    assert job.publish_week(manifest, dry_run=False) == "skipped"
    publish.assert_not_called()
    votes.append(vote)
    batch = job.prepare_batch(manifest)
    assert len(batch) == 115 and batch[79] == job.Example(vote.prompt, vote.answer, False)
    assert kto.validate(job.serialize(batch), manifest) == batch
    validate_splits(build_splits(corpus()))
    report = dry_run(FIXTURES)
    counts = report["counts"]
    assert report["synthetic"] and isinstance(counts, dict) and counts["timechara"] == 50
    train.assert_not_called()
    publish.assert_not_called()
    assert get_settings().model_dump(include=models) == serving

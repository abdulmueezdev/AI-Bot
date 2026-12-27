"""Exercise the allocated session boundary without Colab or Hub access."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from training import sft_checkpoints as sft


def save(path: Path, step: int) -> Path:
    """Write a small simulated Trainer snapshot."""
    folder = path / f"checkpoint-{step}"
    folder.mkdir(parents=True)
    for name in sft.REQUIRED:
        (folder / name).write_bytes(b"state")
    (folder / "trainer_state.json").write_text(json.dumps({"global_step": step}))
    return folder


@pytest.fixture
def session(tmp_path, monkeypatch):
    api = Mock()
    api.model_info.return_value.private = True
    api.snapshot_download.return_value = str(tmp_path / "hub")
    trainer = Mock()
    factory = Mock(return_value=trainer)
    monkeypatch.setattr(sft, "build_trainer", factory)
    monkeypatch.setattr(
        sft, "import_module", lambda _: SimpleNamespace(TrainerCallback=SimpleNamespace)
    )
    args = dict(drive=Mock(), runtime=Mock(), api=api)

    def run(
        *,
        splits=None,
        gpu: str = "NVIDIA L4",
        used_cu: float = 190,
        planned_cu: float = 10,
        runtime_minutes: float = 60,
        max_run_cu: float = 40,
    ):
        releases = args["runtime"].unassign.call_count
        try:
            return sft.run_sft(
                splits or {},
                tmp_path / "drive",
                "owner/private",
                gpu=gpu,
                used_cu=used_cu,
                planned_cu=planned_cu,
                runtime_minutes=runtime_minutes,
                max_run_cu=max_run_cu,
                **args,
            )
        finally:
            assert args["drive"].flush_and_unmount.call_count == releases + 1
            assert args["runtime"].unassign.call_count == releases + 1

    return run, args, factory


@pytest.mark.parametrize(
    "changes",
    [
        dict(gpu="T4"),
        dict(used_cu=200),
        dict(planned_cu=11),
        dict(used_cu=float("nan")),
        dict(planned_cu=0),
        dict(used_cu=0, planned_cu=41),
        dict(max_run_cu=9),
        dict(max_run_cu=41),
        dict(max_run_cu=float("nan")),
        dict(planned_cu=float("inf")),
        dict(runtime_minutes=1),
        dict(runtime_minutes=float("nan")),
        dict(runtime_minutes=float("inf")),
    ],
)
def test_preflight(session, changes):
    run, _, factory = session
    with pytest.raises(ValueError):
        run(**changes)
    factory.assert_not_called()


def test_public_destination(session):
    run, args, factory = session
    args["api"].model_info.return_value.private = False
    with pytest.raises(ValueError, match="Private"):
        run()
    factory.assert_not_called()


def test_fresh_and_failed_upload(session):
    run, args, factory = session
    trainer = factory.return_value
    args["api"].upload_folder.side_effect = OSError("offline")

    def train(resume_from_checkpoint):
        assert resume_from_checkpoint is None
        root = Path(factory.call_args.args[1])
        save(root, 9)
        trainer.add_callback.call_args.args[0].on_save(
            None, SimpleNamespace(global_step=9), None
        )

    trainer.train.side_effect = train
    with pytest.raises(OSError, match="offline"):
        run()
    root = Path(factory.call_args.args[1])
    assert sft.recover(root, root / "empty") == root / "checkpoint-9"
    assert sft.OPTIONS["save_only_model"] is False
    assert sft.OPTIONS["save_total_limit"] == 2


def test_resume_from_hub(session, tmp_path):
    run, args, factory = session

    def snapshot(repo_id, revision, allow_patterns):
        prefix = allow_patterns[0].split("/checkpoint")[0]
        drive = tmp_path / "drive" / prefix
        hub = tmp_path / "hub"
        for step in (1, 9, 10, 11):
            path = save(hub / prefix if step == 10 else drive, step)
            (path / sft.MARKER).write_text(json.dumps(sft.manifest(path)))
        (path / "optimizer.pt").write_bytes(b"torn")
        save(drive, 12)
        return str(hub)

    args["api"].snapshot_download.side_effect = snapshot
    run()
    root = Path(factory.call_args.args[1])
    factory.return_value.train.assert_called_once_with(
        resume_from_checkpoint=str(root / "checkpoint-10")
    )
    assert (root / "checkpoint-10/optimizer.pt").read_bytes() == b"state"
    assert {p.name for p in root.glob("checkpoint-*")} == {
        "checkpoint-9",
        "checkpoint-10",
    }


def test_resolve_best_checkpoint_prefers_best_over_newer_step(tmp_path: Path) -> None:
    run_root = tmp_path / "sft" / "run-a"
    best = save(run_root, 10)
    latest = save(run_root, 11)
    (latest / "trainer_state.json").write_text(
        json.dumps({"global_step": 11, "best_model_checkpoint": str(best)})
    )
    assert sft.resolve_best_checkpoint(tmp_path / "sft") == best.resolve()


def test_resolve_best_checkpoint_falls_back_to_highest_step(tmp_path: Path) -> None:
    run_root = tmp_path / "sft" / "run-a"
    save(run_root, 10)
    latest = save(run_root, 11)
    assert sft.resolve_best_checkpoint(tmp_path / "sft") == latest.resolve()


@pytest.mark.parametrize("flush", [False, True])
def test_training_failure(session, flush):
    run, args, factory = session
    factory.return_value.train.side_effect = RuntimeError("training")
    if flush:
        args["drive"].flush_and_unmount.side_effect = RuntimeError("flush")
    with pytest.raises(RuntimeError, match="flush" if flush else "training"):
        run()


def test_changed_splits_start_separate_run(session):
    run, args, factory = session
    run()
    first = Path(factory.call_args.args[1])
    path = save(first, 5)
    (path / sft.MARKER).write_text(json.dumps(sft.manifest(path)))
    run(splits={"train": []})
    assert Path(factory.call_args.args[1]) != first
    assert path.exists()
    factory.return_value.train.assert_called_with(resume_from_checkpoint=None)
    assert args["runtime"].unassign.call_count == 2
    assert args["drive"].flush_and_unmount.call_count == 2


def test_run_two_isolates_checkpoint_60(session, monkeypatch):
    """Keep the same data and change only the trainer configuration."""
    run, args, factory = session
    old = dict(
        sft.OPTIONS,
        learning_rate=2e-4,
        num_train_epochs=3,
        eval_steps=50,
        save_steps=50,
    )
    del old["lora_dropout"]
    with monkeypatch.context() as patch:
        patch.setattr(sft, "OPTIONS", old)
        run()
    first = Path(factory.call_args.args[1])
    path = save(first, 60)
    (path / sft.MARKER).write_text(json.dumps(sft.manifest(path)))
    run()
    second = Path(factory.call_args.args[1])
    assert first.parent == second.parent
    assert first.name != second.name
    assert args["api"].snapshot_download.call_args.kwargs["allow_patterns"] == [
        f"sft/{second.name}/checkpoint-*/*"
    ]
    factory.return_value.train.assert_called_with(resume_from_checkpoint=None)
    assert sft.recover(first) == path

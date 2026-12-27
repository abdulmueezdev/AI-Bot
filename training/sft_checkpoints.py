"""Guard an allocated Colab session and mirror complete Trainer snapshots."""

import hashlib
import json
import math
import re
import shutil
from time import monotonic
from importlib import import_module
from pathlib import Path
from typing import Any
from uuid import uuid4

from training.build_sft_dataset import Row
from training.colab_sft_gemma4_12b import MODEL, OPTIONS, build_trainer

REQUIRED = {
    "adapter_model.safetensors",
    "adapter_config.json",
    "trainer_state.json",
    "optimizer.pt",
    "scheduler.pt",
    "rng_state.pth",
}
MARKER = "complete.json"


def inventory(path: Path) -> dict[str, str]:
    """Hash Trainer files so torn Drive copies cannot pass recovery."""
    files = {}
    for item in path.iterdir():
        if item.name != MARKER and item.is_file() and item.stat().st_size:
            with item.open("rb") as stream:
                files[item.name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def manifest(path: Path) -> dict[str, str]:
    """Require the optimizer, adapter and matching Trainer step."""
    state = json.loads((path / "trainer_state.json").read_text())
    files = inventory(path)
    if not REQUIRED <= files.keys() or state.get("global_step") != int(
        path.name.split("-")[1]
    ):
        raise ValueError("Incomplete checkpoint")
    return files


def resolve_best_checkpoint(root: Path) -> Path:
    """Resolve the best adapter in the most recently saved valid SFT run."""
    valid: dict[Path, tuple[int, dict[str, Any]]] = {}
    for state_path in root.rglob("checkpoint-*/trainer_state.json"):
        checkpoint = state_path.parent
        if not all(
            (checkpoint / name).is_file()
            for name in ("adapter_config.json", "adapter_model.safetensors")
        ):
            continue
        try:
            step = int(checkpoint.name.removeprefix("checkpoint-"))
            state = json.loads(state_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if state.get("global_step") == step:
            valid[checkpoint.resolve()] = (state_path.stat().st_mtime_ns, state)
    if not valid:
        raise ValueError("No valid adapter checkpoints found")
    runs: dict[Path, list[Path]] = {}
    for checkpoint in valid:
        runs.setdefault(checkpoint.parent, []).append(checkpoint)
    latest_run = max(
        runs,
        key=lambda run: (max(valid[path][0] for path in runs[run]), str(run)),
    )
    latest = max(runs[latest_run], key=lambda path: valid[path][1]["global_step"])
    state = valid[latest][1]
    best = state.get("best_model_checkpoint")
    if best:
        target = Path(best)
        if not target.is_dir():
            target = latest.parent / target.name
        target = target.resolve()
        if target not in valid or target.parent != latest_run:
            raise ValueError("Best adapter checkpoint is missing or invalid")
        return target
    return max(
        runs[latest_run],
        key=lambda path: valid[path][1]["global_step"],
    )


def recover(root: Path, remote: Path | None = None) -> Path | None:
    """Merge verified snapshots by numeric step, isolating interrupted writes."""
    valid: dict[int, Path] = {}
    for source in (root, remote):
        if source is None:
            continue
        for path in source.glob("checkpoint-*"):
            if not re.fullmatch(r"checkpoint-[0-9]+", path.name):
                continue
            step = int(path.name.split("-")[1])
            if step in valid:
                continue
            try:
                if json.loads((path / MARKER).read_text()) != manifest(path):
                    raise ValueError("Checkpoint digest mismatch")
            except (FileNotFoundError, ValueError, AttributeError):
                if source == root:
                    path.rename(root / f"incomplete-{uuid4().hex}")
                continue
            valid[step] = path
    if not valid:
        return None
    latest = valid[max(valid)]
    best = json.loads((latest / "trainer_state.json").read_text()).get(
        "best_model_checkpoint"
    )
    keep = [max(valid)]
    others = sorted(valid, reverse=True)[1:]
    if others:
        keep.append(
            next(
                (s for s in others if best and valid[s].name == Path(best).name),
                others[0],
            )
        )
    for step, path in valid.items():
        if step in keep and path.parent != root:
            shutil.copytree(path, root / path.name)
        elif step not in keep and path.parent == root:
            shutil.rmtree(path)
    return root / latest.name


def run_sft(
    splits: dict[str, list[Row]],
    drive_dir: Path,
    repo_id: str,
    *,
    gpu: str,
    used_cu: float,
    planned_cu: float,
    drive: Any,
    runtime: Any,
    api: Any,
    runtime_minutes: float = 60,
    max_run_cu: float = 40,
) -> Any:
    """Train on mounted Drive with operator budget estimates and a private HfApi repo."""
    try:
        return train(
            splits,
            drive_dir,
            repo_id,
            gpu=gpu,
            used_cu=used_cu,
            planned_cu=planned_cu,
            api=api,
            runtime_minutes=runtime_minutes,
            max_run_cu=max_run_cu,
        )
    finally:
        try:
            drive.flush_and_unmount()
        finally:
            runtime.unassign()


def require_budget(
    gpu: str,
    used_cu: float,
    planned_cu: float,
    runtime_minutes: float = 60,
    max_run_cu: float = 40,
) -> float:
    """Validate the L4 plan and reserve the last minute for checkpointing."""
    if gpu not in {"L4", "NVIDIA L4"} or not (
        all(
            type(v) in (int, float) and math.isfinite(v)
            for v in (used_cu, planned_cu, runtime_minutes, max_run_cu)
        )
        and runtime_minutes > 1
        and 0 <= used_cu < 200
        and 0 < planned_cu <= max_run_cu <= 40
        and planned_cu <= 200 - used_cu
    ):
        raise ValueError(
            "Requires L4, available monthly CU, planned CU within the run cap "
            "(at most 40 CU) and runtime over one minute"
        )
    return monotonic() + (runtime_minutes - 1) * 60


def train(
    splits: dict[str, list[Row]],
    drive_dir: Path,
    repo_id: str,
    *,
    gpu: str,
    used_cu: float,
    planned_cu: float,
    api: Any,
    runtime_minutes: float = 60,
    max_run_cu: float = 40,
) -> Any:
    """Run inside the caller's guarded runtime, including checkpoint recovery."""
    deadline = require_budget(gpu, used_cu, planned_cu, runtime_minutes, max_run_cu)
    info = api.model_info(repo_id)
    if info.private is not True:
        raise ValueError("Private model repository required")
    identity = json.dumps([MODEL, OPTIONS, splits], sort_keys=True).encode()
    prefix = "sft/" + hashlib.sha256(identity).hexdigest()
    root = drive_dir / prefix
    root.mkdir(parents=True, exist_ok=True)
    snapshot = api.snapshot_download(
        repo_id=repo_id,
        revision=info.sha,
        allow_patterns=[prefix + "/checkpoint-*/*"],
    )
    resume = recover(root, Path(snapshot) / prefix)
    check_time(deadline)
    trainer = build_trainer(splits, str(root))

    def mirror() -> None:
        """Publish the retained pair in one Hub commit after Trainer rotation."""
        api.upload_folder(
            repo_id=repo_id,
            folder_path=str(root),
            path_in_repo=prefix,
            allow_patterns=["checkpoint-*/*"],
            delete_patterns=["checkpoint-*/*"],
        )

    return train_until(
        trainer,
        root,
        resume,
        deadline,
        import_module("transformers").TrainerCallback(),
        mirror,
    )


def check_time(deadline: float) -> None:
    """Avoid starting expensive work after the cutoff."""
    if monotonic() >= deadline:
        raise TimeoutError("Colab checkpoint cutoff reached")


def train_until(
    trainer: Any,
    root: Path,
    resume: Path | None,
    deadline: float,
    callback: Any,
    mirror: Any = None,
) -> Any:
    """Seal full snapshots before optional mirroring and stop at a step boundary."""
    interrupted = False

    def stop(args: Any, state: Any, control: Any, **kwargs: Any) -> None:
        nonlocal interrupted
        if monotonic() >= deadline and state.global_step < state.max_steps:
            control.should_save = control.should_training_stop = True
            control.should_evaluate = False
            interrupted = True

    def seal(args: Any, state: Any, control: Any, **kwargs: Any) -> None:
        path = root / f"checkpoint-{state.global_step}"
        (path / MARKER).write_text(json.dumps(manifest(path)))
        if mirror:
            mirror()

    check_time(deadline)
    callback.on_step_end = stop
    callback.on_save = seal
    trainer.add_callback(callback)
    result = trainer.train(resume_from_checkpoint=str(resume) if resume else None)
    if interrupted:
        raise TimeoutError("Resume from the last Colab checkpoint")
    return result

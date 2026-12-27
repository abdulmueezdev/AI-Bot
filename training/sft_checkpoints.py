"""Guard an allocated Colab session and mirror complete Trainer snapshots."""

import hashlib
import json
import math
import re
import shutil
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


def recover(root: Path, remote: Path) -> Path | None:
    """Merge verified snapshots by numeric step, isolating interrupted writes."""
    valid: dict[int, Path] = {}
    for source in (root, remote):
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
        )
    finally:
        try:
            drive.flush_and_unmount()
        finally:
            runtime.unassign()


def require_budget(gpu: str, used_cu: float, planned_cu: float) -> None:
    """Reject non-L4 sessions and plans exceeding the monthly allowance."""
    if gpu not in {"L4", "NVIDIA L4"} or not (
        math.isfinite(used_cu)
        and 0 <= used_cu < 200
        and 0 < planned_cu <= 200 - used_cu
    ):
        raise ValueError("Requires L4 and available monthly CU")


def train(
    splits: dict[str, list[Row]],
    drive_dir: Path,
    repo_id: str,
    *,
    gpu: str,
    used_cu: float,
    planned_cu: float,
    api: Any,
) -> Any:
    """Run inside the caller's guarded runtime, including checkpoint recovery."""
    require_budget(gpu, used_cu, planned_cu)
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
    trainer = build_trainer(splits, str(root))

    def mirror(args: Any, state: Any, control: Any, **kwargs: Any) -> None:
        """Publish the retained pair in one Hub commit after Trainer rotation."""
        path = root / f"checkpoint-{state.global_step}"
        (path / MARKER).write_text(json.dumps(manifest(path)))
        api.upload_folder(
            repo_id=repo_id,
            folder_path=str(root),
            path_in_repo=prefix,
            allow_patterns=["checkpoint-*/*"],
            delete_patterns=["checkpoint-*/*"],
        )

    callback = import_module("transformers").TrainerCallback()
    callback.on_save = mirror
    trainer.add_callback(callback)
    return trainer.train(resume_from_checkpoint=str(resume) if resume else None)

"""CPU-only weekly notebook and release checks."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest

from training import colab_kto_gemma4_12b as kto
from training import weekly_kto as job
from training.test_weekly_kto import feedback, reviewed


@pytest.fixture
def batch(monkeypatch: pytest.MonkeyPatch) -> tuple[list[job.Example], bytes]:
    manifest = reviewed(monkeypatch, 40)
    detector = Mock()
    detector.analyze.return_value = []
    monkeypatch.setattr(job, "analyzer", lambda: detector)
    monkeypatch.setattr(job, "export_feedback", lambda: feedback(50, 30))
    return job.prepare_batch(manifest), manifest


def test_invalid(batch: tuple[list[job.Example], bytes]) -> None:
    rows, manifest = batch
    for damaged in (
        rows[1:],
        rows[:79] + rows[80:],
        rows[:-1],
        rows[:-1] + rows[-2:-1],
        rows[:1] + rows[:1] + rows[2:],
        [job.Example("x", "x@example.com", True)] + rows[1:],
        [job.Example("prompt", "down response 0", True)] + rows[1:],
    ):
        with pytest.raises(ValueError):
            kto.validate(job.serialize(damaged), manifest)
    with pytest.raises(ValueError):
        kto.validate(job.serialize(rows).replace(b"true", b"1", 1), manifest)


@pytest.mark.parametrize(
    "failure", ["", "budget", "public", "invalid", "train", "flush"]
)
def test_notebook(
    batch: tuple[list[job.Example], bytes],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    failure: str,
) -> None:
    rows, manifest = batch
    (tmp_path / "anchors.json").write_bytes(manifest)
    path = tmp_path / "week"
    path.write_bytes(job.serialize(rows[:-1] if failure == "invalid" else rows))
    stack = Mock()
    monkeypatch.setitem(sys.modules, "google.colab", stack)
    monkeypatch.setattr(kto, "import_module", lambda _: stack)
    stack.cuda.get_device_name.return_value = "L4"
    api = stack.HfApi.return_value
    api.dataset_info.return_value.private = failure != "public"
    api.hf_hub_download.return_value = str(path)
    stack.FastModel.from_pretrained.return_value = (Mock(), Mock())
    trainer = stack.KTOTrainer.return_value
    if failure == "train":
        trainer.train.side_effect = RuntimeError
    if failure == "flush":
        stack.drive.flush_and_unmount.side_effect = RuntimeError
    original = kto.run
    monkeypatch.setattr(kto, "run", lambda root, *args: original(tmp_path, *args))
    answers = iter(
        ["org/data", "2026-W52", "200" if failure == "budget" else "198", "2"]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    notebook = Path(kto.__file__).with_suffix(".ipynb")
    programs = [
        compile("".join(c["source"]), str(notebook), "exec")
        for c in json.loads(notebook.read_text())["cells"]
        if c["cell_type"] == "code"
    ]
    with pytest.raises((ValueError, RuntimeError)) if failure else nullcontext():
        for program in programs:
            exec(program, {})
    stack.drive.flush_and_unmount.assert_called_once()
    stack.runtime.unassign.assert_called_once()
    if failure in {"budget", "public", "invalid"}:
        stack.FastModel.from_pretrained.assert_not_called()
        return
    trainer.train.assert_called_once()
    assert [r["label"] for r in stack.Dataset.from_list.call_args.args[0]] == [
        r.label for r in rows
    ]
    assert stack.KTOConfig.call_args.kwargs["push_to_hub"] is False
    if failure == "train":
        trainer.model.save_pretrained.assert_not_called()
    else:
        trainer.model.save_pretrained.assert_called_once_with(
            str(tmp_path / "candidates/2026-W52"), safe_serialization=True
        )

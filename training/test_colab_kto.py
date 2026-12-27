"""CPU-only weekly notebook and release checks."""

import json
import sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock

import pytest

from training import colab_kto_gemma4_12b as kto
from training import sft_checkpoints
from training.test_sft_checkpoints import save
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
    "failure", ["", "budget", "public", "invalid", "train", "flush", "timeout", "cap"]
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
    output = tmp_path / "checkpoints/2026-W52"
    if failure == "timeout":
        clock = Mock(return_value=0)
        monkeypatch.setattr(sft_checkpoints, "monotonic", clock)

        def interrupt(resume_from_checkpoint: str | None) -> None:
            assert resume_from_checkpoint is None
            callback = trainer.add_callback.call_args.args[0]
            state = Mock(global_step=7, max_steps=10)
            control = Mock(should_save=False)
            clock.return_value = 3539
            callback.on_step_end(None, state, control)
            assert not control.should_save
            clock.return_value = 3540
            callback.on_step_end(None, state, control)
            assert control.should_save and control.should_training_stop
            save(output, 7)
            callback.on_save(None, state, control)

        trainer.train.side_effect = interrupt
    if failure == "train":
        trainer.train.side_effect = RuntimeError
    if failure == "flush":
        stack.drive.flush_and_unmount.side_effect = RuntimeError
    original = kto.run
    monkeypatch.setattr(kto, "run", lambda root, *args: original(tmp_path, *args))
    answers = iter(
        [
            "org/data",
            "2026-W52",
            "200" if failure == "budget" else "0" if failure == "cap" else "198",
            "41" if failure == "cap" else "2",
            "60",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    notebook = Path(kto.__file__).with_suffix(".ipynb")
    programs = [
        compile("".join(c["source"]), str(notebook), "exec")
        for c in json.loads(notebook.read_text())["cells"]
        if c["cell_type"] == "code"
    ]
    with (
        pytest.raises((ValueError, RuntimeError, TimeoutError))
        if failure
        else nullcontext()
    ):
        for program in programs:
            exec(program, {})
    stack.drive.flush_and_unmount.assert_called_once()
    stack.runtime.unassign.assert_called_once()
    if failure in {"budget", "cap", "public", "invalid"}:
        stack.FastModel.from_pretrained.assert_not_called()
        return
    assert stack.FastModel.get_peft_model.call_args.kwargs["lora_dropout"] == 0.0
    trainer.train.assert_called_once_with(resume_from_checkpoint=None)
    assert stack.KTOConfig.call_args.kwargs["output_dir"] == str(output)
    if failure == "timeout":
        trainer.model.save_pretrained.assert_not_called()
        trainer.train.side_effect = None
        kto.run(tmp_path, "org/data", "2026-W52", 160, 40)
        trainer.train.assert_called_with(
            resume_from_checkpoint=str(output / "checkpoint-7")
        )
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

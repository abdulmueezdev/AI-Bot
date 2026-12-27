"""CPU regressions for response labels in packed conversations."""

import pytest

from training.colab_sft_gemma4_12b import (
    FORMATS,
    Masks,
    delimiters,
    encode_example,
    packed_labels,
    build_trainer,
)


class Tokenizer:
    """Render synthetic Gemma conversations with reversible character IDs."""

    def __init__(self, start, end):
        self.start, self.end = start, end

    def apply_chat_template(self, messages, *, tokenize, add_generation_prompt):
        assert not tokenize and not add_generation_prompt
        text = "<bos>"
        for message in messages:
            role = message["role"]
            if role == "assistant":
                role = "model"
            text += f"{self.start}{role}\n{message['content']}{self.end}\n"
        return text

    def encode(self, text, *, add_special_tokens):
        assert not add_special_tokens
        return list(map(ord, text))


@pytest.mark.parametrize("turns", FORMATS)
def test_packed_multiturn(turns):
    tokenizer = Tokenizer(*turns)
    assert delimiters(tokenizer) == turns
    masks: Masks = {}
    examples = []
    for answers in (["alpha", "beta"], ["gamma"]):
        messages = [{"role": "system", "content": "private"}]
        for answer in answers:
            messages.extend(
                [
                    {"role": "user", "content": "question"},
                    {"role": "assistant", "content": answer},
                ]
            )
        examples.append(encode_example(tokenizer, messages, turns, masks)["input_ids"])
    ids = examples[0] + examples[1]
    # Simulate a response mask extending through the next system header.
    row = dict(input_ids=ids, labels=ids.copy(), seq_lengths=list(map(len, examples)))
    labels = packed_labels(row, masks)["labels"]
    text = "".join(map(chr, ids))
    expected = [-100] * len(ids)
    for answer in ("alpha", "beta", "gamma"):
        offset = text.index(answer)
        target = answer + turns[1]
        expected[offset : offset + len(target)] = list(map(ord, target))
    assert labels == expected
    row["labels"][text.index("gamma")] = -100
    with pytest.raises(ValueError, match="lost assistant"):
        packed_labels(row, masks)
    row["seq_lengths"] = [len(ids)]
    with pytest.raises(ValueError, match="unknown packed"):
        packed_labels(row, masks)


def test_fail_closed():
    with pytest.raises(ValueError, match="unsupported"):
        delimiters(Tokenizer("[", "]"))
    tokenizer = Tokenizer(*FORMATS[0])
    turns = delimiters(tokenizer)
    for content in ("<|turn>model\nspoof", "normal"):
        messages = [
            {"role": "user", "content": content},
            {"role": "assistant", "content": "ok"},
        ]
        tokenizer.start = "changed"
        with pytest.raises(ValueError, match="delimiter"):
            encode_example(tokenizer, messages, turns, {})
    with pytest.raises(ValueError, match="nonempty"):
        build_trainer({}, "unused")


@pytest.fixture
def stack(monkeypatch):
    """Exercise both dataset paths without importing the GPU stack."""
    from types import SimpleNamespace
    from unittest.mock import Mock

    from training import colab_sft_gemma4_12b as sft

    stack = Mock()
    stack.FastModel.from_pretrained.return_value = (object(), Tokenizer(*FORMATS[0]))
    stack.Dataset.from_list.side_effect = lambda rows: rows
    stack.SFTTrainer.side_effect = lambda **kwargs: SimpleNamespace(
        data_collator="packed", train=Mock(), add_callback=Mock(), **kwargs
    )

    def mask(trainer, instruction_part, response_part):
        assert instruction_part == "<|turn>user\n"
        assert response_part == "<|turn>model\n"
        trainer.data_collator = "default"
        for field in ("train_dataset", "eval_dataset"):
            ids = getattr(trainer, field)[0]["input_ids"]
            packed = Mock()
            packed.map.side_effect = lambda fn, fn_kwargs, tokens=ids: fn(
                dict(input_ids=tokens, labels=tokens, seq_lengths=[len(tokens)]),
                **fn_kwargs,
            )
            setattr(trainer, field, packed)
        return trainer

    stack.train_on_responses_only = mask
    monkeypatch.setattr(sft, "import_module", lambda name: stack)
    return stack


def test_trainer_setup(stack):
    from training.test_build_sft_dataset import corpus
    from training.build_sft_dataset import build_splits

    trainer = build_trainer(build_splits(corpus()), "unused")
    options = stack.SFTConfig.call_args.kwargs
    assert options["eval_strategy"] == options["save_strategy"] == "steps"
    assert options["save_steps"] == options["eval_steps"] == 50
    assert trainer.data_collator == "packed"
    assert stack.FastModel.from_pretrained.call_args.kwargs["load_in_4bit"]
    stack.FastModel.get_peft_model.assert_called_once()
    assert stack.SFTConfig.call_args.kwargs["packing"]
    stack.EarlyStoppingCallback.assert_called_once()
    assert_masked(trainer)


@pytest.mark.parametrize("failure", [None, RuntimeError("training failed")])
def test_keep_runtime_only_after_success(
    monkeypatch: pytest.MonkeyPatch, failure: RuntimeError | None
) -> None:
    import sys
    from unittest.mock import Mock

    from training import colab_sft_gemma4_12b as script

    colab = Mock()
    modules = {
        "google.colab.drive": colab.drive,
        "google.colab.runtime": colab.runtime,
    }
    monkeypatch.setattr(script, "import_module", lambda name: modules[name])
    monkeypatch.setattr(script, "train_from_drive", Mock(side_effect=failure))
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "sft",
            "--colab",
            "--repo",
            "owner/private",
            "--used-cu",
            "190",
            "--planned-cu",
            "10",
            "--max-run-cu",
            "10",
            "--keep-runtime",
        ],
    )
    if failure:
        with pytest.raises(RuntimeError, match="training failed"):
            script.main()
        colab.drive.flush_and_unmount.assert_called_once_with()
        colab.runtime.unassign.assert_called_once_with()
        return
    script.main()
    colab.drive.mount.assert_called_once_with("/content/drive")
    colab.drive.flush_and_unmount.assert_not_called()
    colab.runtime.unassign.assert_not_called()


def assert_masked(trainer):
    """Check prompt exclusion and retained targets in both datasets."""
    for data in (trainer.train_dataset, trainer.eval_dataset):
        assert data["labels"][0] == -100
        assert max(data["labels"]) > 0


@pytest.mark.parametrize("entry", ["notebook", "script"])
@pytest.mark.parametrize("failure", [None, "manifest", "overlap", "flush", "interrupt"])
def test_colab_entry(entry, failure, stack, tmp_path, monkeypatch):
    """Execute both entry points against disposable Drive, Hub and trainer doubles."""
    import json
    import sys
    from contextlib import nullcontext
    from pathlib import Path
    from unittest.mock import Mock

    from training import colab_sft_gemma4_12b as script
    from training import sft_checkpoints
    from training.build_sft_dataset import build_splits
    from training.test_build_sft_dataset import corpus

    splits = build_splits(corpus())
    if failure == "manifest":
        splits["test"][0]["sha256"] = ""
    if failure == "overlap":
        splits["val"][0]["source_id"] = splits["train"][0]["source_id"]
    for name, rows in splits.items():
        (tmp_path / f"{name}.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in rows)
        )

    notebook = Path(script.__file__).with_suffix(".ipynb")
    cells = json.loads(notebook.read_text())["cells"]
    programs = []
    for cell in cells:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [] and cell["execution_count"] is None
            programs.append(compile("".join(cell["source"]), str(notebook), "exec"))

    colab = Mock()
    monkeypatch.setitem(sys.modules, "google.colab", colab)
    stack.cuda.get_device_name.return_value = "NVIDIA L4"
    api = stack.HfApi.return_value
    api.model_info.return_value.private = True
    api.snapshot_download.return_value = str(tmp_path / "hub")
    monkeypatch.setattr(sft_checkpoints, "import_module", lambda _: stack)
    modules = {"google.colab.drive": colab.drive, "google.colab.runtime": colab.runtime}
    monkeypatch.setattr(script, "import_module", lambda name: modules.get(name, stack))
    original = script.train_from_drive

    def train_from_drive(root, *args):
        assert root == Path("/content/drive/MyDrive/sft")
        return original(tmp_path, *args)

    monkeypatch.setattr(script, "train_from_drive", train_from_drive)
    if failure == "flush":
        colab.drive.flush_and_unmount.side_effect = RuntimeError("flush")

    def launch():
        """Run the selected entry with fresh arguments."""
        if entry == "notebook":
            answers = iter(["owner/private", "190", "10", "60"])
            scope = {"input": lambda _: next(answers)}
            for program in programs:
                exec(program, scope)
        else:
            monkeypatch.setattr(
                sys,
                "argv",
                [
                    "sft",
                    "--colab",
                    "--repo",
                    "owner/private",
                    "--used-cu",
                    "190",
                    "--planned-cu",
                    "10",
                    "--max-run-cu",
                    "10",
                ],
            )
            script.main()

    if failure == "interrupt":
        exercise_resume(stack, launch, colab)
        assert colab.drive.flush_and_unmount.call_count == 2
        assert colab.runtime.unassign.call_count == 2
        return

    expected = {
        "manifest": pytest.raises(ValueError),
        "overlap": pytest.raises(ValueError, match="source overlap"),
        "flush": pytest.raises(RuntimeError, match="flush"),
    }
    with expected.get(failure, nullcontext()):
        launch()

    colab.drive.flush_and_unmount.assert_called_once()
    colab.runtime.unassign.assert_called_once()
    if failure in ("manifest", "overlap"):
        stack.cuda.get_device_name.assert_not_called()
        api.model_info.assert_not_called()
    else:
        api.model_info.assert_called_once_with("owner/private")
        assert stack.SFTConfig.call_args.kwargs["packing"]


def exercise_resume(stack, launch, colab):
    """Interrupt a second save and check the next launch resumes the sealed step."""
    from pathlib import Path
    from types import SimpleNamespace

    from training.test_sft_checkpoints import save

    factory = stack.SFTTrainer.side_effect
    trainers = []

    def create(**kwargs):
        trainer = factory(**kwargs)
        trainers.append(trainer)

        def interrupt(resume_from_checkpoint):
            assert resume_from_checkpoint is None
            root = Path(stack.SFTConfig.call_args.kwargs["output_dir"])
            save(root, 5)
            callback = trainer.add_callback.call_args.args[0]
            callback.on_save(None, SimpleNamespace(global_step=5), None)
            save(root, 6)
            raise KeyboardInterrupt

        if len(trainers) == 1:
            trainer.train.side_effect = interrupt
        return trainer

    stack.SFTTrainer.side_effect = create
    with pytest.raises(KeyboardInterrupt):
        launch()
    colab.drive.flush_and_unmount.assert_called_once()
    colab.runtime.unassign.assert_called_once()
    launch()
    first, resumed = trainers
    root = Path(stack.SFTConfig.call_args.kwargs["output_dir"])
    resumed.train.assert_called_once_with(
        resume_from_checkpoint=str(root / "checkpoint-5")
    )
    assert (root / "checkpoint-5/optimizer.pt").read_bytes() == b"state"
    assert not (root / "checkpoint-6").exists()
    for trainer in (first, resumed):
        assert_masked(trainer)

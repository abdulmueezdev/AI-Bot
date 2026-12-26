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
    assert trainer.data_collator == "packed"
    assert stack.FastModel.from_pretrained.call_args.kwargs["load_in_4bit"]
    stack.FastModel.get_peft_model.assert_called_once()
    assert stack.SFTConfig.call_args.kwargs["packing"]
    stack.EarlyStoppingCallback.assert_called_once()
    for data in (trainer.train_dataset, trainer.eval_dataset):
        assert data["labels"][0] == -100
        assert max(data["labels"]) > 0


@pytest.mark.parametrize("entry", ["notebook", "script"])
@pytest.mark.parametrize("failure", [None, "manifest", "flush"])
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
    monkeypatch.setattr(
        script, "train_from_drive", lambda root, *args: original(tmp_path, *args)
    )
    if failure == "flush":
        colab.drive.flush_and_unmount.side_effect = RuntimeError("flush")
    expected = {"manifest": ValueError, "flush": RuntimeError}
    with pytest.raises(expected[failure]) if failure else nullcontext():
        if entry == "notebook":
            answers = iter(["owner/private", "190", "10"])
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
                ],
            )
            script.main()

    colab.drive.flush_and_unmount.assert_called_once()
    colab.runtime.unassign.assert_called_once()
    if failure == "manifest":
        stack.cuda.get_device_name.assert_not_called()
        api.model_info.assert_not_called()
    else:
        api.model_info.assert_called_once_with("owner/private")
        assert stack.SFTConfig.call_args.kwargs["packing"]

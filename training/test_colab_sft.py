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


def test_trainer_setup(monkeypatch):
    """Exercise both dataset paths without importing the GPU stack."""
    from types import SimpleNamespace
    from unittest.mock import Mock

    from training import colab_sft_gemma4_12b as sft
    from training.test_build_sft_dataset import corpus
    from training.build_sft_dataset import build_splits

    stack = Mock()
    stack.FastModel.from_pretrained.return_value = (object(), Tokenizer(*FORMATS[0]))
    stack.Dataset.from_list.side_effect = lambda rows: rows
    stack.SFTTrainer.side_effect = lambda **kwargs: SimpleNamespace(
        data_collator="packed", **kwargs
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
    trainer = build_trainer(build_splits(corpus()), "unused")
    assert trainer.data_collator == "packed"
    assert stack.FastModel.from_pretrained.call_args.kwargs["load_in_4bit"]
    stack.FastModel.get_peft_model.assert_called_once()
    assert stack.SFTConfig.call_args.kwargs["packing"]
    stack.EarlyStoppingCallback.assert_called_once()
    for data in (trainer.train_dataset, trainer.eval_dataset):
        assert data["labels"][0] == -100
        assert max(data["labels"]) > 0

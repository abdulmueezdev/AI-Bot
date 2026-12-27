"""Build the offline Gemma trainer. Configuration inspection needs only Python."""

import argparse
import json
import re
import sys
from importlib import import_module
from pathlib import Path
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from training.build_sft_dataset import SPLITS, Row, validate_splits
else:
    from build_sft_dataset import SPLITS, Row, validate_splits

MODEL = "unsloth/gemma-4-12b-it"
OPTIONS: dict[str, Any] = dict(
    packing=True,
    packing_strategy="bfd",
    max_length=2048,
    per_device_train_batch_size=1,
    per_device_eval_batch_size=1,
    gradient_accumulation_steps=8,
    learning_rate=5e-5,
    lora_dropout=0.05,
    num_train_epochs=2,
    eval_strategy="steps",
    eval_steps=15,
    save_strategy="steps",
    save_steps=15,
    save_only_model=False,
    save_total_limit=2,
    load_best_model_at_end=True,
    metric_for_best_model="eval_loss",
    greater_is_better=False,
    report_to="none",
)
FORMATS = (("<|turn>", "<turn|>"), ("<start_of_turn>", "<end_of_turn>"))
Masks = dict[tuple[int, ...], list[int]]


def delimiters(tokenizer: Any) -> tuple[str, str]:
    """Resolve a supported turn pair from an actual two-role rendering."""
    probe = [{"role": role, "content": "probe"} for role in ("user", "assistant")]
    text = tokenizer.apply_chat_template(
        probe, tokenize=False, add_generation_prompt=False
    )
    for start, end in FORMATS:
        if (
            start + "user\n" in text
            and start + "model\n" in text
            and text.count(end) == 2
        ):
            return start, end
    raise ValueError("unsupported Gemma turn delimiters")


def encode_example(
    tokenizer: Any, messages: list[Row], turns: tuple[str, str], masks: Masks
) -> Row:
    """Record exact assistant spans before packing can join unrelated examples."""
    start, end = turns
    if any(
        marker in m["content"] for m in messages for pair in FORMATS for marker in pair
    ):
        raise ValueError("embedded turn delimiter")
    text = tokenizer.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=False
    )
    pattern = re.escape(start) + r"(system|user|model)\n(.*?)" + re.escape(end)
    matches = list(re.finditer(pattern, text, re.S))
    roles = ["model" if m["role"] == "assistant" else m["role"] for m in messages]
    if (
        [m[1] for m in matches] != roles
        or text.count(start) != len(roles)
        or text.count(end) != len(roles)
    ):
        raise ValueError("unexpected turn delimiters or roles")
    ids = tokenizer.encode(text, add_special_tokens=False)
    if len(ids) > OPTIONS["max_length"]:
        raise ValueError("example exceeds packing limit")
    labels = [-100] * len(ids)
    for match, message in zip(matches, messages, strict=True):
        if match[1] != "model":
            continue
        if message["content"].strip() not in match[2]:
            raise ValueError("missing assistant content")
        left, right = [
            tokenizer.encode(text[:pos], add_special_tokens=False)
            for pos in (match.start(2), match.end())
        ]
        if (
            ids[: len(left)] != left
            or ids[: len(right)] != right
            or len(left) >= len(right)
        ):
            raise ValueError("unstable response token boundary")
        labels[len(left) : len(right)] = ids[len(left) : len(right)]
    masks[tuple(ids)] = labels
    return {"input_ids": ids}


def packed_labels(row: Row, masks: Masks) -> Row:
    """Bound Unsloth targets by original spans, including at packed system turns."""
    ids = row["input_ids"]
    expected: list[int] = []
    for size in row["seq_lengths"]:
        key = tuple(ids[len(expected) : len(expected) + size])
        if key not in masks or len(key) != size:
            raise ValueError("unknown packed example")
        expected.extend(masks[key])
    if len(expected) != len(ids) or not expected:
        raise ValueError("incomplete pack")
    for target, actual in zip(expected, row["labels"], strict=True):
        if target != -100 and actual != target:
            raise ValueError("lost assistant target")
    return {"labels": expected}


def attach_adapter(
    fast: Any, model: Any, *, lora_dropout: float = OPTIONS["lora_dropout"]
) -> Any:
    """Configure language-only QLoRA for offline training."""
    return fast.get_peft_model(
        model,
        r=16,
        lora_alpha=32,
        # Unsloth 2026.12.16 only skips fast LoRA patching for nonzero dropout
        # when UNSLOTH_FUSED_LORA_DROPOUT=0.
        lora_dropout=lora_dropout,
        bias="none",
        finetune_vision_layers=False,
        finetune_language_layers=True,
        finetune_attention_modules=True,
        finetune_mlp_modules=True,
        use_gradient_checkpointing="unsloth",
    )


def build_trainer(splits: dict[str, list[Row]], output_dir: str) -> Any:
    """Validate curated splits and construct a masked Colab trainer without starting it."""
    validate_splits(splits)
    fast = import_module("unsloth").FastModel
    mask = import_module("unsloth.chat_templates").train_on_responses_only
    trl = import_module("trl")
    dataset = import_module("datasets").Dataset
    stopping = import_module("transformers").EarlyStoppingCallback
    model, processor = fast.from_pretrained(
        model_name=MODEL, load_in_4bit=True, max_seq_length=OPTIONS["max_length"]
    )
    tokenizer = getattr(processor, "tokenizer", processor)
    turns = delimiters(tokenizer)
    masks: Masks = {}
    data = {
        name: dataset.from_list(
            [
                encode_example(tokenizer, row["messages"], turns, masks)
                for row in splits[name]
            ]
        )
        for name in ("train", "val")
    }
    options = OPTIONS.copy()
    model = attach_adapter(fast, model, lora_dropout=options.pop("lora_dropout"))
    trainer = trl.SFTTrainer(
        model=model,
        processing_class=tokenizer,
        args=trl.SFTConfig(output_dir=output_dir, **options),
        train_dataset=data["train"],
        eval_dataset=data["val"],
        callbacks=[stopping(early_stopping_patience=2)],
    )
    # Retain TRL's packing-aware position IDs when Unsloth swaps collators.
    collator = trainer.data_collator
    trainer = mask(
        trainer,
        instruction_part=turns[0] + "user\n",
        response_part=turns[0] + "model\n",
    )
    trainer.data_collator = collator
    for field in ("train_dataset", "eval_dataset"):
        packed = getattr(trainer, field)
        setattr(trainer, field, packed.map(packed_labels, fn_kwargs={"masks": masks}))
    return trainer


def train_from_drive(
    root: Path,
    repo: str,
    used_cu: float,
    planned_cu: float,
    runtime_minutes: float = 60,
    max_run_cu: float = 40,
) -> None:
    """Validate builder output against the ordered corpus manifest before GPU access."""
    from training.sft_checkpoints import train

    splits = {}
    for name in SPLITS:
        with (root / f"{name}.jsonl").open(encoding="utf-8") as stream:
            splits[name] = [json.loads(line) for line in stream]
    validate_splits(splits)
    train(
        splits,
        root / "checkpoints",
        repo,
        gpu=import_module("torch").cuda.get_device_name(0),
        used_cu=used_cu,
        planned_cu=planned_cu,
        runtime_minutes=runtime_minutes,
        max_run_cu=max_run_cu,
        api=import_module("huggingface_hub").HfApi(),
    )


def main() -> None:
    """Inspect configuration locally or run with an operator-supplied Colab budget."""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--colab", action="store_true")
    parser.add_argument("--repo")
    parser.add_argument("--used-cu", type=float)
    parser.add_argument("--planned-cu", type=float)
    parser.add_argument(
        "--max-run-cu",
        type=float,
        default=40,
        help="Per-run CU cap (default and maximum 40)",
    )
    parser.add_argument("--runtime-minutes", type=float, default=60)
    parser.add_argument(
        "--keep-runtime",
        action="store_true",
        help="Leave Drive mounted and the Colab runtime assigned after training",
    )
    args = parser.parse_args()
    if args.dry_run:
        print(json.dumps(dict(model_name=MODEL, load_in_4bit=True, **OPTIONS)))
        return
    drive = import_module("google.colab.drive")
    runtime = import_module("google.colab.runtime")
    succeeded = False
    try:
        if not args.repo or args.used_cu is None or args.planned_cu is None:
            parser.error("--colab requires --repo, --used-cu and --planned-cu")
        drive.mount("/content/drive")
        train_from_drive(
            Path("/content/drive/MyDrive/sft"),
            args.repo,
            args.used_cu,
            args.planned_cu,
            args.runtime_minutes,
            args.max_run_cu,
        )
        succeeded = True
    finally:
        if not (args.keep_runtime and succeeded):
            try:
                drive.flush_and_unmount()
            finally:
                runtime.unassign()


if __name__ == "__main__":
    if not __package__:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    main()

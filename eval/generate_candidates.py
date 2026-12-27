"""Generate deterministic batched replies for the locked Kafka evaluation suite."""

import argparse
import inspect
import json
import re
import sys
from collections.abc import Iterator, Sequence
from importlib import import_module
from pathlib import Path
from typing import Any, NotRequired, TextIO, TypedDict

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.candidate import SYSTEM_PROMPT as SYSTEM_PROMPT, conversation
from eval.run_suite import FIXTURES, load_fixture
from training.sft_checkpoints import resolve_best_checkpoint

FIXTURE_NAMES = ("eqbench", "personagym", "timechara", "honeyhive")
BATCH_SIZE = 4


class Prompt(TypedDict):
    id: str
    prompt: str
    neutral: NotRequired[bool]


class Candidate(TypedDict):
    id: str
    response: str


def locked_prompts(
    fixtures: Path = FIXTURES, suite_version: str = "v1"
) -> list[Prompt]:
    """Load prompts only from the hash-locked suite fixtures."""
    prompts = [
        Prompt(id=row["id"], prompt=row["prompt"], neutral=name == "honeyhive")
        for name in FIXTURE_NAMES
        for row in load_fixture(fixtures, name, suite_version)
    ]
    ids = [row["id"] for row in prompts]
    if len(ids) != len(set(ids)) or any(not row["prompt"].strip() for row in prompts):
        raise ValueError("Invalid or duplicate locked prompt")
    return prompts


def prompt_batches(prompts: list[Prompt], size: int) -> Iterator[list[Prompt]]:
    """Preserve fixture order while splitting prompts into fixed-size batches."""
    if size < 1:
        raise ValueError("Batch size must be positive")
    for start in range(0, len(prompts), size):
        yield prompts[start : start + size]


def apply_chat_template(
    tokenizer: Any, conversations: list[list[dict[str, str]]]
) -> Any:
    """Disable Gemma thinking where supported and render with tokenizer fallback."""
    render = tokenizer.apply_chat_template
    kwargs: dict[str, object] = dict(
        tokenize=True,
        add_generation_prompt=True,
        padding=True,
        return_dict=True,
        return_tensors="pt",
    )
    try:
        parameters = inspect.signature(render).parameters.values()
        supports_thinking = any(
            parameter.name == "enable_thinking"
            or parameter.kind is inspect.Parameter.VAR_KEYWORD
            for parameter in parameters
        )
    except (TypeError, ValueError):
        supports_thinking = False
    if supports_thinking:
        kwargs["enable_thinking"] = False
    try:
        return render(conversations, **kwargs)
    except TypeError:
        kwargs.pop("enable_thinking", None)
        return render(conversations, **kwargs)


def conversations_for(
    batch: list[Prompt], with_temporal_guard: bool = False
) -> list[list[dict[str, str]]]:
    """Route each turn independently, even across suite boundaries in a batch."""
    return [
        conversation(
            row["prompt"],
            neutral=row.get("neutral", False),
            with_temporal_guard=with_temporal_guard,
        )
        for row in batch
    ]


def clean_response(response: str) -> str:
    """Remove a residual Gemma thought channel before saving the answer."""
    return re.sub(
        r"<\|channel(?:\|)?>thought\b.*?(?:<\|channel(?:\|)?>|<channel\|>)",
        "",
        response,
        flags=re.DOTALL,
    ).strip()


def inference_model(base_model: str, adapter_path: Path | None) -> tuple[Any, Any]:
    """Load through Unsloth, with a Transformers 4-bit fallback."""
    torch = import_module("torch")
    fast = None
    try:
        fast = import_module("unsloth").FastModel
    except ModuleNotFoundError as error:
        if error.name != "unsloth":
            raise
    if fast is None:
        transformers = import_module("transformers")
        processor = transformers.AutoTokenizer.from_pretrained(base_model)
        quantization = transformers.BitsAndBytesConfig(
            load_in_4bit=True, bnb_4bit_compute_dtype=torch.bfloat16
        )
        model = transformers.AutoModelForCausalLM.from_pretrained(
            base_model,
            device_map="auto",
            quantization_config=quantization,
            torch_dtype=torch.bfloat16,
            use_safetensors=True,
        )
    else:
        model, processor = fast.from_pretrained(
            model_name=base_model, load_in_4bit=True, max_seq_length=2048
        )
    if adapter_path is not None:
        model = import_module("peft").PeftModel.from_pretrained(
            model, str(adapter_path.resolve()), local_files_only=True
        )
    if fast is not None:
        model = fast.for_inference(model) or model
    model.eval()
    return model, getattr(processor, "tokenizer", processor)


def generate_batches(
    base_model: str,
    adapter_path: Path | None,
    prompts: list[Prompt],
    batch_size: int,
    with_temporal_guard: bool = False,
) -> Iterator[list[Candidate]]:
    """Yield finished batches so a later inference failure preserves earlier rows."""
    if adapter_path is not None and not all(
        (adapter_path / name).is_file()
        for name in ("adapter_config.json", "adapter_model.safetensors")
    ):
        raise ValueError("A local PEFT adapter directory is required")
    model, tokenizer = inference_model(base_model, adapter_path)
    torch = import_module("torch")
    tokenizer.padding_side = "left"
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    for batch in prompt_batches(prompts, batch_size):
        conversations = conversations_for(batch, with_temporal_guard)
        inputs = apply_chat_template(tokenizer, conversations).to(model.device)
        with torch.inference_mode():
            outputs = model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=320,
                pad_token_id=tokenizer.pad_token_id,
            )
        prompt_width = inputs["input_ids"].shape[-1]
        replies = []
        for row, tokens in zip(batch, outputs, strict=True):
            response = clean_response(
                tokenizer.decode(tokens[prompt_width:], skip_special_tokens=True)
            )
            if not response:
                raise ValueError(f"Empty adapter response for {row['id']}")
            replies.append(Candidate(id=row["id"], response=response))
        yield replies


def write_rows(stream: TextIO, rows: list[Candidate]) -> None:
    """Append one completed inference batch to the candidate file."""
    for row in rows:
        stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    stream.flush()


def write_jsonl(path: Path, rows: list[Candidate]) -> None:
    """Write the exact id/response JSONL accepted by run_suite."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        write_rows(stream, rows)


def main(argv: Sequence[str] | None = None) -> None:
    """Generate candidate JSONL or validate locked prompts without loading a model."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-model", help="Gemma base model ID or local directory")
    parser.add_argument("--suite-version", choices=("v1", "v2"), default="v1")
    parser.add_argument("--with-temporal-guard", action="store_true")
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--base-only", action="store_true", help="Generate without LoRA"
    )
    source.add_argument(
        "--adapter-path", type=Path, help="Local PEFT adapter directory"
    )
    source.add_argument("--checkpoint-root", type=Path)
    parser.add_argument("--output-jsonl", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    prompts = locked_prompts(suite_version=args.suite_version)
    if args.limit is not None:
        if args.limit < 1:
            parser.error("--limit must be positive")
        prompts = prompts[: args.limit]
    if args.batch_size < 1:
        parser.error("--batch-size must be positive")
    if args.dry_run:
        if args.output_jsonl:
            write_jsonl(
                args.output_jsonl,
                [
                    Candidate(
                        id=row["id"], response=f"Dry run response for {row['id']}."
                    )
                    for row in prompts
                ],
            )
        print(f"Validated {len(prompts)} locked prompts; model loading skipped.")
        return
    if (
        not args.base_model
        or not args.output_jsonl
        or not (args.adapter_path or args.checkpoint_root or args.base_only)
    ):
        parser.error(
            "provide --base-model, --output-jsonl and an adapter source or --base-only"
        )
    try:
        adapter_path = (
            resolve_best_checkpoint(args.checkpoint_root)
            if args.checkpoint_root
            else args.adapter_path
        )
        if adapter_path is None and not args.base_only:
            raise ValueError("Adapter path is required")
        args.output_jsonl.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with args.output_jsonl.open("w", encoding="utf-8") as stream:
            for batch in generate_batches(
                args.base_model,
                adapter_path,
                prompts,
                args.batch_size,
                args.with_temporal_guard,
            ):
                write_rows(stream, batch)
                count += len(batch)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Wrote {count} candidate replies to {args.output_jsonl}")


if __name__ == "__main__":
    main()

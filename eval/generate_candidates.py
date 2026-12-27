"""Generate deterministic batched replies for the locked Kafka evaluation suite."""

import argparse
import json
import sys
from collections.abc import Iterator, Sequence
from importlib import import_module
from pathlib import Path
from typing import TypedDict

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.run_suite import FIXTURES, load_fixture

FIXTURE_NAMES = ("eqbench", "personagym", "timechara", "honeyhive")
BATCH_SIZE = 4


class Prompt(TypedDict):
    id: str
    prompt: str


class Candidate(TypedDict):
    id: str
    response: str


def locked_prompts(fixtures: Path = FIXTURES) -> list[Prompt]:
    """Load prompts only from the hash-locked suite fixtures."""
    prompts = [
        Prompt(id=row["id"], prompt=row["prompt"])
        for name in FIXTURE_NAMES
        for row in load_fixture(fixtures, name)
    ]
    ids = [row["id"] for row in prompts]
    if len(ids) != len(set(ids)) or any(not row["prompt"].strip() for row in prompts):
        raise ValueError("Invalid or duplicate locked prompt")
    return prompts


def prompt_batches(
    prompts: list[Prompt], size: int = BATCH_SIZE
) -> Iterator[list[Prompt]]:
    """Preserve fixture order while splitting prompts into fixed-size batches."""
    if size < 1:
        raise ValueError("Batch size must be positive")
    for start in range(0, len(prompts), size):
        yield prompts[start : start + size]


def generate_replies(
    base_model: str, adapter_path: Path, prompts: list[Prompt]
) -> list[Candidate]:
    """Run greedy 4-bit adapter inference in deterministic batches."""
    if not all(
        (adapter_path / name).is_file()
        for name in ("adapter_config.json", "adapter_model.safetensors")
    ):
        raise ValueError("A local PEFT adapter directory is required")
    transformers = import_module("transformers")
    peft = import_module("peft")
    torch = import_module("torch")
    tokenizer = transformers.AutoTokenizer.from_pretrained(base_model)
    tokenizer.padding_side = "left"
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = transformers.AutoModelForCausalLM.from_pretrained(
        base_model,
        device_map="auto",
        load_in_4bit=True,
        torch_dtype=torch.bfloat16,
        use_safetensors=True,
    )
    model = peft.PeftModel.from_pretrained(
        model, str(adapter_path.resolve()), local_files_only=True
    )
    model.eval()
    replies: list[Candidate] = []
    for batch in prompt_batches(prompts):
        conversations = [[{"role": "user", "content": row["prompt"]}] for row in batch]
        inputs = tokenizer.apply_chat_template(
            conversations,
            tokenize=True,
            add_generation_prompt=True,
            padding=True,
            return_dict=True,
            return_tensors="pt",
        ).to(model.device)
        with torch.inference_mode():
            outputs = model.generate(
                **inputs,
                do_sample=False,
                max_new_tokens=320,
                pad_token_id=tokenizer.pad_token_id,
            )
        prompt_width = inputs["input_ids"].shape[-1]
        for row, tokens in zip(batch, outputs, strict=True):
            response = tokenizer.decode(
                tokens[prompt_width:], skip_special_tokens=True
            ).strip()
            if not response:
                raise ValueError(f"Empty adapter response for {row['id']}")
            replies.append(Candidate(id=row["id"], response=response))
    return replies


def write_jsonl(path: Path, rows: list[Candidate]) -> None:
    """Write the exact id/response JSONL accepted by run_suite."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")


def main(argv: Sequence[str] | None = None) -> None:
    """Generate candidate JSONL or validate the locked prompts without a model."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-model", help="Gemma base model ID or local directory")
    parser.add_argument(
        "--adapter-path", type=Path, help="Local PEFT adapter directory"
    )
    parser.add_argument("--output-jsonl", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    prompts = locked_prompts()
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
    if not args.base_model or not args.adapter_path or not args.output_jsonl:
        parser.error("--base-model, --adapter-path and --output-jsonl are required")
    try:
        rows: list[Candidate] = generate_replies(
            args.base_model, args.adapter_path, prompts
        )
        write_jsonl(args.output_jsonl, rows)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Wrote {len(rows)} candidate replies to {args.output_jsonl}")


if __name__ == "__main__":
    main()

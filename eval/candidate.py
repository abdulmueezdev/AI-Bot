"""Candidate reply sources and explicitly configured hybrid retrieval."""

import json
from collections.abc import Callable
from importlib import import_module
from pathlib import Path

from backend.app.temporal_guard import check_temporal_boundary
from eval.retrieval import hybrid as hybrid

SYSTEM_PROMPT = "You are Franz Kafka in Prague before June 1924. Respond concisely in character with quiet irony, grounded observation, and pre-1924 knowledge only."


def conversation(
    prompt: str, *, neutral: bool = False, with_temporal_guard: bool = False
) -> list[dict[str, str]]:
    """Render neutral canaries or the Kafka system turn with the production cue."""
    user = {"role": "user", "content": prompt}
    if neutral:
        return [user]
    system = SYSTEM_PROMPT
    if with_temporal_guard:
        boundary = check_temporal_boundary(prompt)
        if boundary.triggered and boundary.system_cue:
            system += "\n\n" + boundary.system_cue
    return [{"role": "system", "content": system}, user]


def response_object(fields: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate keys and unexpected response fields."""
    row = dict(fields)
    if len(fields) != 2 or set(row) != {"id", "response"}:
        raise ValueError("Expected id and response")
    return row


def read_replies(
    path: Path, prompts: dict[str, str], *, subset: set[str] | None = None
) -> dict[str, str]:
    """Require the full suite or an explicitly allowed exact subset."""
    replies: dict[str, str] = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line, object_pairs_hook=response_object)
            if not isinstance(row, dict):
                raise ValueError("Expected response object")
            key, reply = row.get("id"), row.get("response")
            if (
                not isinstance(key, str)
                or key not in prompts
                or key in replies
                or not isinstance(reply, str)
                or not reply.strip()
            ):
                raise ValueError("Invalid or duplicate candidate response")
            replies[key] = reply
    if replies.keys() != prompts.keys() and replies.keys() != subset:
        raise ValueError("Incomplete candidate responses")
    return replies


def local_generator(
    adapter: Path, base: Path
) -> Callable[[str | list[dict[str, str]]], str]:
    """Load only explicit local safetensors, with no remote model code."""
    if not (base / "config.json").is_file() or not all(
        (adapter / name).is_file()
        for name in ("adapter_config.json", "adapter_model.safetensors")
    ):
        raise ValueError("Local base model and adapter required")
    transformers = import_module("transformers")
    peft = import_module("peft")
    tokenizer = transformers.AutoTokenizer.from_pretrained(
        str(base.resolve()), local_files_only=True
    )
    model = transformers.AutoModelForCausalLM.from_pretrained(
        str(base.resolve()),
        local_files_only=True,
        use_safetensors=True,
        device_map="auto",
    )
    tuned = peft.PeftModel.from_pretrained(
        model, str(adapter.resolve()), local_files_only=True
    )
    tuned.eval()

    def generate(prompt: str | list[dict[str, str]]) -> str:
        """Decode generated tokens only."""
        inputs = tokenizer.apply_chat_template(
            conversation(prompt) if isinstance(prompt, str) else prompt,
            add_generation_prompt=True,
            return_tensors="pt",
            return_dict=True,
        ).to(tuned.device)
        output = tuned.generate(**inputs, max_new_tokens=320, do_sample=False)
        reply: str = tokenizer.decode(
            output[0, inputs["input_ids"].shape[-1] :], skip_special_tokens=True
        )
        if not reply.strip():
            raise ValueError("Empty adapter response")
        return reply

    return generate

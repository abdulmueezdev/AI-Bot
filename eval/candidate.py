"""Candidate reply sources and explicitly configured hybrid retrieval."""

import json
import math
import os
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit


def response_object(fields: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate keys and unexpected response fields."""
    row = dict(fields)
    if len(fields) != 2 or set(row) != {"id", "response"}:
        raise ValueError("Expected id and response")
    return row


def read_replies(path: Path, prompts: dict[str, str]) -> dict[str, str]:
    """Require one nonempty reply for every locked probe ID."""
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
    if replies.keys() != prompts.keys():
        raise ValueError("Incomplete candidate responses")
    return replies


def local_generator(adapter: Path, base: Path) -> Callable[[str], str]:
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

    def generate(prompt: str) -> str:
        """Decode generated tokens only."""
        inputs = tokenizer.apply_chat_template(
            [{"role": "user", "content": prompt}],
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


def hybrid(path: Path) -> tuple[dict[str, list[str]], dict[str, list[SimpleNamespace]]]:
    """Query Supabase using operator judgments and corresponding 512d embeddings."""
    import httpx

    url = os.environ.get("SUPABASE_URL", "")
    key = os.environ.get("SUPABASE_KEY", "").strip()
    if urlsplit(url).scheme != "https" or not urlsplit(url).hostname or not key:
        raise ValueError("Set SUPABASE_URL and SUPABASE_KEY for hybrid retrieval")
    cases = json.loads(path.read_bytes())
    if not isinstance(cases, list) or not cases:
        raise ValueError("Missing hybrid queries")
    judgments = {}
    for case in cases:
        if not isinstance(case, dict) or set(case) != {
            "prompt",
            "relevant",
            "embedding",
        }:
            raise ValueError("Invalid hybrid case")
        prompt, ids, vector = case["prompt"], case["relevant"], case["embedding"]
        if (
            not isinstance(prompt, str)
            or not prompt.strip()
            or prompt in judgments
            or not isinstance(ids, list)
            or not ids
            or any(not isinstance(k, str) or not k.strip() for k in ids)
            or not isinstance(vector, list)
            or len(vector) != 512
            or any(type(x) not in (int, float) or not math.isfinite(x) for x in vector)
        ):
            raise ValueError("Invalid hybrid query")
        judgments[prompt] = ids
    rankings = {}
    with httpx.Client(
        base_url=url, headers={"apikey": key, "Authorization": f"Bearer {key}"}
    ) as client:
        for case in cases:
            response = client.post(
                "/rest/v1/rpc/hybrid_search_kafka",
                json={
                    "query_text": case["prompt"],
                    "query_embedding": json.dumps(case["embedding"]),
                    "match_count": 5,
                },
            )
            rows = response.raise_for_status().json()
            if not isinstance(rows, list):
                raise ValueError("Invalid hybrid response")
            rankings[case["prompt"]] = [
                SimpleNamespace(metadata={"chunk_key": row["chunk_key"]})
                for row in rows
            ]
    return judgments, rankings

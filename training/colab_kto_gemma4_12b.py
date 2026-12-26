"""Operator-started KTO on a frozen private weekly export."""

import json
import re
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from training import weekly_kto as job
from training.colab_sft_gemma4_12b import MODEL, attach_adapter
from training.sft_checkpoints import require_budget


def validate(data: bytes, manifest: bytes) -> list[job.Example]:
    """Reconstruct the publisher's exact blend from distinct sanitized feedback."""
    lines = data.decode().splitlines()
    # Publisher appends ceil(3 * votes / 7) anchors.
    count = 7 * len(lines) // 10
    detector = job.analyzer()
    votes = []
    seen = set()
    for line in lines[:count]:
        row = json.loads(line)
        if not isinstance(row, dict) or set(row) != {"prompt", "completion", "label"}:
            raise ValueError("Invalid feedback schema")
        pair = row["prompt"], row["completion"]
        if (
            not isinstance(row["label"], bool)
            or any(
                not isinstance(value, str)
                or value != " ".join(value.split())
                or job.scrub(value, detector) != value
                for value in pair
            )
            or pair in seen
        ):
            raise ValueError("Invalid feedback")
        seen.add(pair)
        votes.append(job.Example(*pair, row["label"]))
    expected = job.blend(votes, manifest)
    if not expected or job.serialize(expected) != data:
        raise ValueError("Invalid vote totals or replay")
    return expected


def fit(rows: list[job.Example], output: str) -> Any:
    """Train a fresh adapter without Hub writes or external reporting."""
    fast = import_module("unsloth").FastModel
    trl = import_module("trl")
    model, processor = fast.from_pretrained(
        model_name=MODEL, load_in_4bit=True, max_seq_length=2048
    )
    tokenizer = getattr(processor, "tokenizer", processor)
    dataset = import_module("datasets").Dataset.from_list(
        [
            dict(
                prompt=[dict(role="user", content=row.prompt)],
                completion=[dict(role="assistant", content=row.completion)],
                label=row.label,
            )
            for row in rows
        ]
    )
    trainer = trl.KTOTrainer(
        model=attach_adapter(fast, model),
        processing_class=tokenizer,
        train_dataset=dataset,
        args=trl.KTOConfig(
            output_dir=output,
            num_train_epochs=1,
            per_device_train_batch_size=2,
            gradient_accumulation_steps=4,
            learning_rate=5e-6,
            bf16=True,
            report_to="none",
            save_strategy="no",
            push_to_hub=False,
        ),
    )
    trainer.train()
    return trainer.model


def run(root: Path, repo: str, week: str, used: float, planned: float) -> None:
    """Read one private Hub revision and retain only a new Drive candidate."""
    require_budget(import_module("torch").cuda.get_device_name(0), used, planned)
    if not re.fullmatch(r"[0-9]{4}-W(0[1-9]|[1-4][0-9]|5[0-3])", week):
        raise ValueError("Invalid week")
    api = import_module("huggingface_hub").HfApi()
    info = api.dataset_info(repo)
    if info.private is not True or not info.sha:
        raise ValueError("Private dataset revision required")
    path = api.hf_hub_download(
        repo_id=repo,
        repo_type="dataset",
        revision=info.sha,
        filename=f"data/{week}.jsonl",
    )
    rows = validate(Path(path).read_bytes(), (root / "anchors.json").read_bytes())
    target = root / "candidates" / week
    if target.exists():
        raise FileExistsError("Candidate already exists")
    with TemporaryDirectory() as output:
        model = fit(rows, output)
        target.mkdir(parents=True)
        model.save_pretrained(str(target), safe_serialization=True)

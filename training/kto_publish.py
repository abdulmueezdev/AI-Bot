"""Private weekly dataset commits and sample-free review notifications."""

import base64
import json
import os
import re

import httpx


def _repository(name: str) -> str:
    """Allow only an owner and repository in provider paths."""
    value = os.environ[name]
    if not re.fullmatch(r"[\w-]+/[\w-][\w.-]*", value, re.ASCII):
        raise ValueError
    return value


def _dataset(client: httpx.Client, repo: str, week: str, data: bytes) -> None:
    """Require a private snapshot and condition the write on its exact head."""
    url = f"https://huggingface.co/api/datasets/{repo}"
    headers = {"Authorization": "Bearer " + os.environ["HF_TOKEN"]}
    info = client.get(url, headers=headers).raise_for_status().json()
    head = info["sha"]
    if (
        info["private"] is not True
        or info["id"] != repo
        or not re.fullmatch("[a-f0-9]{40}", head)
        or not isinstance(info["siblings"], list)
    ):
        raise ValueError
    path = f"data/{week}.jsonl"
    if path in {item["rfilename"] for item in info["siblings"]}:
        existing = client.get(
            f"https://huggingface.co/datasets/{repo}/resolve/{head}/{path}",
            headers=headers,
            follow_redirects=True,
        )
        if existing.raise_for_status().content != data:
            raise ValueError
        return

    records = [
        {"key": "header", "value": {"summary": week, "parentCommit": head}},
        {
            "key": "file",
            "value": {
                "path": path,
                "encoding": "base64",
                "content": base64.b64encode(data).decode(),
            },
        },
    ]
    response = client.post(
        url + "/commit/main",
        headers={**headers, "Content-Type": "application/x-ndjson"},
        content="".join(json.dumps(row) + "\n" for row in records),
    )
    if not re.fullmatch(
        "[a-f0-9]{40}", response.raise_for_status().json()["commitOid"]
    ):
        raise ValueError


def _issue(client: httpx.Client, repo: str, week: str) -> None:
    """Check both open and closed issues before notifying the operator."""
    url = f"https://api.github.com/repos/{repo}/issues"
    headers = {"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]}
    title = f"Weekly KTO review {week}"
    page = 1
    while True:
        params: dict[str, str | int] = {"state": "all", "per_page": 100, "page": page}
        rows = client.get(url, headers=headers, params=params).raise_for_status().json()
        if not isinstance(rows, list):
            raise ValueError
        if any("pull_request" not in row and row["title"] == title for row in rows):
            return
        if len(rows) < 100:
            break
        page += 1

    link = (
        f"https://colab.research.google.com/github/{repo}/blob/main/"
        "training/colab_kto_gemma4_12b.ipynb"
    )
    body = f"[Open in Colab L4]({link})\n\nSelect an L4 and check the CU budget."
    response = client.post(url, headers=headers, json={"title": title, "body": body})
    if response.status_code != 201:
        raise ValueError


def publish(week: str, data: bytes, transport: httpx.BaseTransport | None) -> None:
    """Use separate scoped credentials for the two fixed provider origins."""
    dataset = _repository("HF_DATASET_REPO")
    github = _repository("GITHUB_REPOSITORY")
    with httpx.Client(transport=transport, timeout=60) as client:
        _dataset(client, dataset, week, data)
        _issue(client, github, week)

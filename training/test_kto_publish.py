"""Exercise weekly publication against isolated Hub and GitHub transports."""

import base64
import json
import sys
from datetime import UTC
from datetime import datetime
from typing import Any

import httpx
import pytest

from training import weekly_kto as job
from training.test_weekly_kto import feedback, reviewed

WHEN = datetime.fromisoformat("2027-01-04T00:30:00+01:00")
WEEK = "2026-W53"


class Providers:
    """Record externally observable effects including ambiguous timeouts."""

    def __init__(self) -> None:
        self.private: object = True
        self.files: list[bytes] = []
        self.issues: list[dict[str, Any]] = []
        self.calls: list[str] = []
        self.failure = ""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        if request.url.host == "api.github.com":
            assert self.files and path == "/repos/org/project/issues"
            assert request.headers["Authorization"] == "Bearer gh-fixture"
            if request.method == "GET":
                assert request.url.params["state"] == "all"
                return httpx.Response(200, json=self.issues)
            self.issues.append(json.loads(request.content))
            if self.failure == "issue":
                raise httpx.ReadTimeout("private diagnostics")
            return httpx.Response(201)

        assert request.url.host == "huggingface.co"
        assert request.headers["Authorization"] == "Bearer hf-fixture"
        filename = f"data/{WEEK}.jsonl"
        if path == "/api/datasets/org/private":
            assert request.method == "GET"
            return httpx.Response(
                200,
                json={
                    "private": self.private,
                    "id": "org/private",
                    "sha": "a" * 40,
                    "siblings": [{"rfilename": filename}] if self.files else [],
                },
            )
        if request.method == "GET":
            assert path == f"/datasets/org/private/resolve/{'a' * 40}/{filename}"
            return httpx.Response(200, content=self.files[0])
        assert path == "/api/datasets/org/private/commit/main"
        header, file = map(json.loads, request.content.splitlines())
        assert header["value"]["parentCommit"] == "a" * 40
        assert file["value"]["path"] == filename
        if self.failure == "upload":
            return httpx.Response(503)
        self.files.append(base64.b64decode(file["value"]["content"]))
        if self.failure == "timeout":
            raise httpx.ReadTimeout("private diagnostics")
        return httpx.Response(200, json={"commitOid": "b" * 40})


@pytest.fixture
def manifest(monkeypatch: pytest.MonkeyPatch) -> bytes:
    monkeypatch.setenv("HF_TOKEN", "hf-fixture")
    monkeypatch.setenv("HF_DATASET_REPO", "org/private")
    monkeypatch.setenv("GITHUB_TOKEN", "gh-fixture")
    monkeypatch.setenv("GITHUB_REPOSITORY", "org/project")
    monkeypatch.setattr(job, "export_feedback", lambda: feedback(50, 30))
    return reviewed(monkeypatch, 35)


def run(manifest: bytes, providers: Providers, dry: bool = False) -> str:
    return job.publish_week(
        manifest,
        scheduled_at=WHEN,
        dry_run=dry,
        transport=httpx.MockTransport(providers),
    )


@pytest.mark.parametrize("privacy", [False, None, "true", 1])
def test_private_only(manifest: bytes, privacy: object) -> None:
    providers = Providers()
    providers.private = privacy
    with pytest.raises(job.ExportError):
        run(manifest, providers)
    assert providers.calls == ["/api/datasets/org/private"]


@pytest.mark.parametrize("failure", ["upload", "timeout", "issue"])
def test_retry(manifest: bytes, failure: str) -> None:
    providers = Providers()
    providers.failure = failure
    with pytest.raises(job.ExportError) as error:
        run(manifest, providers)
    assert error.value.__context__ is None
    if failure != "issue":
        assert len(providers.calls) == 2 and not providers.issues
    providers.failure = ""
    assert run(manifest, providers) == run(manifest, providers) == WEEK
    (data,) = providers.files
    rows = list(map(json.loads, data.splitlines()))
    assert len(rows) == 115
    assert all(set(row) == {"prompt", "completion", "label"} for row in rows)
    (issue,) = providers.issues
    assert issue["title"] == f"Weekly KTO review {WEEK}"
    assert issue["body"].startswith(
        "[Open in Colab L4](https://colab.research.google.com/github/org/project/"
        "blob/main/training/colab_kto_gemma4_12b.ipynb)"
    )
    for text in ("response", "excerpt", "fixture", "org/private"):
        assert text not in json.dumps(issue)


def test_changed_batch(manifest: bytes) -> None:
    providers = Providers()
    providers.files.append(b"different")
    with pytest.raises(job.ExportError):
        run(manifest, providers)
    assert len(providers.calls) == 2 and not providers.issues


def test_no_writes(manifest: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    providers = Providers()
    assert run(manifest, providers, dry=True) == "dry-run"
    monkeypatch.setattr(job, "export_feedback", lambda: feedback(49, 30))
    assert run(manifest, providers) == "skipped"
    assert not providers.calls


def test_scheduler(
    manifest: bytes, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exercise the scheduled command through isolated Hub and issue endpoints."""
    providers = Providers()
    week = datetime.now(UTC).strftime("%G-W%V")
    monkeypatch.setattr(sys.modules[__name__], "WEEK", week)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", providers)
    monkeypatch.setenv("KTO_ANCHORS_JSON", manifest.decode())
    monkeypatch.setattr(sys, "argv", ["training.weekly_kto"])
    assert job.main() == 0
    assert capsys.readouterr().out == "Weekly KTO dry-run\n"
    sys.argv.append("--publish")
    monkeypatch.setattr(job, "export_feedback", lambda: feedback(49, 30))
    assert job.main() == 0
    assert capsys.readouterr().out == "Weekly KTO skipped\n"
    assert not providers.calls

    monkeypatch.setattr(job, "export_feedback", lambda: feedback(50, 30))
    providers.private = False
    assert job.main() == 1
    assert capsys.readouterr().out == "Weekly KTO failed\n"
    assert not providers.files and not providers.issues

    providers.private = True
    for _ in range(2):
        assert job.main() == 0
        assert capsys.readouterr().out == f"Weekly KTO {week}\n"
    assert len(providers.files) == len(providers.issues) == 1
    assert "colab_kto_gemma4_12b.ipynb" in providers.issues[0]["body"]

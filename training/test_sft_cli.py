"""CPU checks for the SFT command-line entry point."""

import json
import subprocess
import sys

import pytest

from training import colab_sft_gemma4_12b as script


def test_dry_run() -> None:
    """Report the complete checkpoint configuration without loading the GPU stack."""
    run = subprocess.run(
        [sys.executable, script.__file__, "--dry-run"],
        capture_output=True,
        check=True,
    )
    assert json.loads(run.stdout) == dict(
        model_name=script.MODEL, load_in_4bit=True, **script.OPTIONS
    )


@pytest.mark.parametrize("failure", [None, RuntimeError("training failed")])
def test_keep_runtime_only_after_success(
    monkeypatch: pytest.MonkeyPatch, failure: RuntimeError | None
) -> None:
    from unittest.mock import Mock

    colab = Mock()
    modules = {
        "google.colab.drive": colab.drive,
        "google.colab.runtime": colab.runtime,
    }
    monkeypatch.setattr(script, "import_module", lambda name: modules[name])
    monkeypatch.setattr(script, "train_from_drive", Mock(side_effect=failure))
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
            "--max-run-cu",
            "10",
            "--keep-runtime",
        ],
    )
    if failure:
        with pytest.raises(RuntimeError, match="training failed"):
            script.main()
        colab.drive.flush_and_unmount.assert_called_once_with()
        colab.runtime.unassign.assert_called_once_with()
        return
    script.main()
    colab.drive.mount.assert_called_once_with("/content/drive")
    colab.drive.flush_and_unmount.assert_not_called()
    colab.runtime.unassign.assert_not_called()

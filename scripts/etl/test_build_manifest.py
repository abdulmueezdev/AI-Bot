import json
from dataclasses import asdict
from pathlib import Path

import pytest

from build_manifest import main
from ingest_pre1924 import main as ingest
from test_ingest_pre1924 import fixture


def test_manifest(tmp_path: Path) -> None:
    source = fixture(tmp_path / "text", b"\xef\xbb\xbfReview\r\n")
    row = asdict(source)
    del row["reviewed_sha256"]
    metadata = tmp_path / "metadata.json"
    output = tmp_path / "reviewed.json"
    args = [str(metadata), "--output", str(output)]
    rows = [row, dict(row, source_id="a")]
    metadata.write_text(json.dumps(rows))
    assert main(args) == 0
    first = output.read_bytes()
    assert json.loads(first)[1]["reviewed_sha256"] == source.reviewed_sha256
    metadata.write_text(json.dumps(rows[::-1]))
    assert main(args) == 0
    assert first == output.read_bytes()
    assert ingest(["--dry-run", "--manifest", str(output)]) == 0
    for field, value in [
        ("era_year", 1925),
        ("rights_evidence", " "),
        ("reviewed_sha256", "wrong"),
        ("location", "https://example.invalid"),
        ("location", str(tmp_path)),
        ("publication_year", True),
    ]:
        metadata.write_text(json.dumps([{**row, field: value}]))
        with pytest.raises(SystemExit, match="2"):
            main(args)
        assert output.read_bytes() == first

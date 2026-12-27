import json
import subprocess
from itertools import count
from dataclasses import asdict, replace
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from google import genai

import storage
from embedding import embed_documents
from ingest_pre1924 import CLASSICAL, KAFKA, main, section_fixtures
from test_embedding import Memory
from test_ingest_pre1924 import fixture


@pytest.fixture
def database():
    """Keep a disposable offline cluster across CLI restarts."""
    container = subprocess.check_output(
        [
            "docker",
            "run",
            "-d",
            "--rm",
            "--network=none",
            "--user=postgres",
            "pgvector/pgvector:pg17",
            "sleep",
            "180",
        ],
        text=True,
    ).strip()
    try:
        subprocess.run(
            [
                "docker",
                "exec",
                container,
                "bash",
                "-ec",
                "initdb -D /tmp/db >/dev/null; pg_ctl -D /tmp/db -l /tmp/log -w start",
            ],
            check=True,
        )

        def sql(query: str) -> str:
            return subprocess.check_output(
                [
                    "docker",
                    "exec",
                    "-i",
                    container,
                    "psql",
                    "-XqAt",
                    "-v",
                    "ON_ERROR_STOP=1",
                ],
                input=query,
                text=True,
            ).strip()

        migrations = Path(__file__).parents[2] / "backend/supabase/migrations"
        sql(
            "CREATE ROLE anon; CREATE ROLE authenticated; CREATE ROLE service_role BYPASSRLS;"
            + "\n".join(
                next(migrations.glob(f"00{i}_*.sql")).read_text() for i in (1, 3, 4, 4)
            )
        )
        yield sql
    finally:
        subprocess.run(["docker", "rm", "-f", container], check=True)


@pytest.fixture
def offline(database, monkeypatch: pytest.MonkeyPatch):
    """Route CLI writes to disposable SQL and advance a virtual quota clock."""
    ticks = count(100000, 60)

    def embed(*args, **kwargs):
        return embed_documents(*args, clock=lambda: float(next(ticks)), **kwargs)

    monkeypatch.setattr(storage, "embed_documents", embed)
    client = MagicMock()
    connect = MagicMock(return_value=client)
    monkeypatch.setattr(storage, "create_client", connect)
    for name in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(name, "dummy")
    state = Memory()
    monkeypatch.setattr(storage, "Checkpoint", lambda _: state)
    factory = genai.Client

    def respond(request: httpx.Request) -> httpx.Response:
        docs = json.loads(request.content)["requests"]
        return httpx.Response(
            200, json={"embeddings": [{"values": [1.0] * 512}] * len(docs)}
        )

    def sdk(api_key: str) -> genai.Client:
        return factory(
            api_key=api_key,
            http_options={"client_args": {"transport": httpx.MockTransport(respond)}},
        )

    monkeypatch.setattr(storage.genai, "Client", sdk)

    def execute() -> MagicMock:
        name, params = client.rpc.call_args.args
        assert name == "commit_knowledge"
        payload = json.dumps(params["batch"]).replace("'", "''")
        result = database(
            f"SET ROLE service_role; SELECT commit_knowledge('{payload}',{params['growth']})"
        )
        if client.rpc.call_count == 1:
            raise ConnectionError
        return MagicMock(data=int(result))

    client.rpc.return_value.execute.side_effect = execute
    return connect, client, state


def test_cli_recovery(database, tmp_path: Path, offline) -> None:
    """Lose the acknowledgment after PostgreSQL commits, then replay."""
    source = fixture(tmp_path / "text", b"Reviewed body " * 300)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([asdict(source)]))
    args = ["--manifest", str(manifest)]
    connect, client, state = offline
    assert main(["--dry-run", *args]) == 0
    connect.assert_not_called()
    assert (
        database(
            "SELECT has_function_privilege('anon','commit_knowledge(jsonb,bigint)','execute')"
        )
        == "f"
    )

    write = ["--resume", *args, "--row-bytes", "50000", "--index-bytes", "50000"]
    snapshot = "SELECT to_json(k) FROM knowledge_chunks k ORDER BY chunk_key"
    with pytest.raises(ConnectionError):
        main(write)
    first = database(snapshot)
    assert len(first.splitlines()) == 2 and not state.state.offsets
    state.state.requests.clear()
    assert main(write) == main(write) == 0
    assert client.rpc.call_count == 2 and database(snapshot) == first
    database("TRUNCATE knowledge_chunks")
    state.state.requests.clear()
    state.state.offsets.clear()
    assert main([*write[:-1], "200000000"]) == 2
    assert not database(snapshot) and not state.state.offsets
    state.state.requests.clear()
    assert main(write) == 0
    assert database(snapshot) == first


def test_fifty_documents(
    database, offline, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Replay the same manifest across a lost acknowledgment and a full table."""
    connect, client, state = offline
    works = [
        replace(
            fixture(tmp_path / str(i), f"Reviewed body {i}".encode()),
            source_id=str(i),
            edition=f"Edition {i}",
            domain=CLASSICAL if i % 2 else KAFKA,
            era_year=1924,
        )
        for i in range(34)
    ]
    sections = list(section_fixtures())
    sources = [*works, *sections, replace(works[0], source_id="late", era_year=1925)]
    assert len(sources) == 50
    manifest = tmp_path / "fifty.json"
    manifest.write_text(json.dumps([asdict(source) for source in sources]))
    args = ["--manifest", str(manifest)]
    totals = dict(
        accepted=46,
        chunks=46,
        skipped=4,
        later_content=1,
        invalid_section=1,
        excluded=1,
        unknown_topic=1,
    )
    for _ in range(2):
        assert main(["--dry-run", *args]) == 0
        assert json.loads(capsys.readouterr().out) == totals
    connect.assert_not_called()

    expected = {}
    for source in [*works, *sections[:12]]:
        header = (
            f"[Source: {source.edition} | Section: {source.section or 'Full text'}"
            f" | Era: {source.era_year} | Domain: {source.domain}]"
        )
        expected[header] = (
            source.domain,
            source.era_year,
            Path(source.location).read_text().strip(),
        )

    write = ["--resume", *args, "--row-bytes", "50000", "--index-bytes", "50000"]
    assert main(write) == 2
    assert json.loads(capsys.readouterr().out) == totals
    connect.assert_not_called()
    write.append("--allow-skipped")
    snapshot = "SELECT to_json(k) FROM knowledge_chunks k ORDER BY chunk_key"
    with pytest.raises(ConnectionError):
        main(write)
    assert database("SELECT count(*) FROM knowledge_chunks") == "25"
    assert not state.state.offsets
    assert main(write) == 0
    assert json.loads(capsys.readouterr().out) == dict(totals, confirmed=46, pending=0)
    clean = database(snapshot)
    rows = [json.loads(line) for line in clean.splitlines()]
    assert len(rows) == len(expected) == 46
    for row in rows:
        assert set(row) == {
            "chunk_key",
            "content",
            "context_header",
            "domain",
            "era_year",
            "embedding",
            "search_vector",
        }
        assert row["era_year"] <= 1924
        assert len(json.loads(row["embedding"])) == 512
        assert expected.pop(row["context_header"]) == (
            row["domain"],
            row["era_year"],
            row["content"],
        )

    database("""
        TRUNCATE knowledge_chunks;
        INSERT INTO knowledge_chunks(chunk_key,domain,era_year,content,embedding)
        SELECT 'seed-' || i, 'kafka_canon', 1911, 'seed',
               array_fill(1::real, ARRAY[512])::extensions.halfvec
        FROM generate_series(1,24975) i;
    """)
    state.state.offsets.clear()
    assert main(write) == 2
    assert json.loads(capsys.readouterr().out) == dict(totals, confirmed=25, pending=21)
    assert database("SELECT count(*) FROM knowledge_chunks") == "25000"
    database("DELETE FROM knowledge_chunks WHERE chunk_key LIKE 'seed-%'")
    calls = client.rpc.call_count
    assert main(write) == main(write) == 0
    assert client.rpc.call_count == calls + 1
    assert database(snapshot) == clean

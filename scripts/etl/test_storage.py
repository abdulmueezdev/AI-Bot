import json
import subprocess
from dataclasses import asdict
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
from google import genai

import storage
from ingest_pre1924 import main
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


def test_cli_recovery(
    database, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lose the acknowledgment after PostgreSQL commits, then replay."""
    source = fixture(tmp_path / "text", b"Reviewed body " * 300)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([asdict(source)]))
    args = ["--manifest", str(manifest)]
    client = MagicMock()
    connect = MagicMock(return_value=client)
    monkeypatch.setattr(storage, "create_client", connect)
    for name in ("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(name, "dummy")
    assert main(["--dry-run", *args]) == 0
    connect.assert_not_called()
    assert (
        database(
            "SELECT has_function_privilege('anon','commit_knowledge(jsonb,bigint)','execute')"
        )
        == "f"
    )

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
